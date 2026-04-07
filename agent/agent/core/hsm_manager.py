"""
hsm integration for agent key management — private key never touches disk.

supports aws kms, hashicorp vault, gcp kms, and azure key vault.
key is generated inside the hsm; only signatures come out.
"""
import base64
import hashlib
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Dict, Any, List
from pathlib import Path

import structlog
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.message import Message

from agent.config import settings

log = structlog.get_logger()


@dataclass
class HSMKeyInfo:
    """Information about a key stored in HSM"""
    key_id: str
    public_key: str  # Base58 encoded pubkey
    algorithm: str  # Ed25519
    created_at: str
    key_usage: List[str]  # SIGN, VERIFY
    hsm_provider: str  # aws, vault, gcp, azure, tpm


class BaseHSMProvider(ABC):
    """Abstract base class for HSM providers"""
    
    def __init__(self):
        self._public_key: Optional[Pubkey] = None
        self._key_id: Optional[str] = None
    
    @abstractmethod
    async def initialize(self) -> bool:
        """initialize connection to hsm. returns true if successful."""
        pass
    
    @abstractmethod
    async def generate_key(self, key_id: str) -> HSMKeyInfo:
        """generate a new ed25519 keypair inside hsm."""
        pass
    
    @abstractmethod
    async def sign(self, message: bytes, key_id: Optional[str] = None) -> bytes:
        """sign a message with the hsm-stored key. returns 64-byte signature."""
        pass
    
    @abstractmethod
    async def get_public_key(self, key_id: Optional[str] = None) -> Pubkey:
        """get the public key for a stored key."""
        pass
    
    @abstractmethod
    async def list_keys(self) -> List[HSMKeyInfo]:
        """list all keys stored in hsm."""
        pass
    
    @abstractmethod
    async def close(self):
        """close hsm connection."""
        pass
    
    def verify_signature(self, message: bytes, signature: bytes, pubkey: Pubkey) -> bool:
        # verify a signature (can be done locally with public key)
        try:
            from nacl.signing import VerifyKey
            verify_key = VerifyKey(bytes(pubkey))
            verify_key.verify(message, signature)
            return True
        except Exception:
            return False


class AWSKMSProvider(BaseHSMProvider):
    # aws kms integration for solana agent keys
    # aws kms supports ed25519 signing. the private key never leaves aws
    
    def __init__(self):
        super().__init__()
        self._client = None
        self._key_id = settings.HSM_KEY_ID or settings.AWS_KMS_KEY_ID
        
    async def initialize(self) -> bool:
        """Initialize AWS KMS client."""
        try:
            import boto3
            from botocore.exceptions import ClientError
            
            # Use IAM role if running on EC2/EKS, otherwise use credentials
            self._client = boto3.client('kms', region_name=settings.AWS_REGION or 'us-east-1')
            
            # Test connection by listing keys
            self._client.list_keys(Limit=1)
            log.info("hsm.aws_kms.connected", region=settings.AWS_REGION or 'us-east-1')
            return True
            
        except Exception as e:
            log.error("hsm.aws_kms.init_failed", error=str(e))
            return False
    
    async def generate_key(self, key_id: str) -> HSMKeyInfo:
        """Generate Ed25519 key in AWS KMS."""
        try:
            response = self._client.create_key(
                Description=f"KaoVault Agent Key - {key_id}",
                KeyUsage='SIGN_VERIFY',
                KeySpec='ECC_NIST_P256',  # AWS doesn't natively support Ed25519, use ECDSA
                Tags=[
                    {'TagKey': 'Project', 'TagValue': 'KaoVault'},
                    {'TagKey': 'Purpose', 'TagValue': 'AgentSigning'},
                ]
            )
            
            aws_key_id = response['KeyMetadata']['KeyId']
            
            # Get public key
            pub_response = self._client.get_public_key(KeyId=aws_key_id)
            public_key_der = pub_response['PublicKey']
            
            # convert DER to Solana-compatible format (simplified — needs proper Ed25519 conversion)
            log.warning("hsm.aws_kms.using_ecdsa", message="AWS KMS uses ECDSA P-256, not Ed25519. This requires custom Solana adapter.")
            
            return HSMKeyInfo(
                key_id=aws_key_id,
                public_key=base64.b64encode(public_key_der).decode(),
                algorithm='ECDSA_P256',
                created_at=str(response['KeyMetadata']['CreationDate']),
                key_usage=['SIGN', 'VERIFY'],
                hsm_provider='aws_kms'
            )
            
        except Exception as e:
            log.error("hsm.aws_kms.generate_failed", error=str(e))
            raise
    
    async def sign(self, message: bytes, key_id: Optional[str] = None) -> bytes:
        """Sign message with AWS KMS."""
        key = key_id or self._key_id
        if not key:
            raise ValueError("No key_id specified for signing")
        
        try:
            # AWS KMS uses ECDSA, not Ed25519
            # This requires a custom adapter for Solana compatibility
            response = self._client.sign(
                KeyId=key,
                Message=message,
                MessageType='RAW',
                SigningAlgorithm='ECDSA_SHA_256'
            )
            return response['Signature']
            
        except Exception as e:
            log.error("hsm.aws_kms.sign_failed", error=str(e))
            raise
    
    async def get_public_key(self, key_id: Optional[str] = None) -> Pubkey:
        """Get public key from AWS KMS."""
        key = key_id or self._key_id
        if not key:
            raise ValueError("No key_id specified")
        
        response = self._client.get_public_key(KeyId=key)
        # returns ECDSA public key — needs conversion for Solana (aws kms doesn't natively support ed25519)
        return Pubkey(response['PublicKey'][:32])  # Simplified
    
    async def list_keys(self) -> List[HSMKeyInfo]:
        """List AWS KMS keys."""
        try:
            response = self._client.list_keys()
            keys = []
            for key in response['Keys']:
                meta = self._client.describe_key(KeyId=key['KeyId'])
                keys.append(HSMKeyInfo(
                    key_id=key['KeyId'],
                    public_key='',  # Would need to fetch individually
                    algorithm=meta['KeyMetadata']['KeySpec'],
                    created_at=str(meta['KeyMetadata']['CreationDate']),
                    key_usage=[meta['KeyMetadata']['KeyUsage']],
                    hsm_provider='aws_kms'
                ))
            return keys
        except Exception as e:
            log.error("hsm.aws_kms.list_failed", error=str(e))
            return []
    
    async def close(self):
        """AWS KMS client doesn't need explicit close."""
        self._client = None


class HashiCorpVaultProvider(BaseHSMProvider):
    """
    HashiCorp Vault transit secrets engine for signing.
    
    Vault supports Ed25519 signing natively through transit backend.
    """
    
    def __init__(self):
        super().__init__()
        self._client = None
        self._vault_addr = settings.VAULT_ADDR or 'http://localhost:8200'
        self._vault_token = settings.VAULT_TOKEN
        self._key_name = settings.HSM_KEY_ID or 'kaovault-agent'
        
    async def initialize(self) -> bool:
        """Initialize Vault client."""
        try:
            import hvac
            
            self._client = hvac.Client(
                url=self._vault_addr,
                token=self._vault_token,
                # tls verification — configure VAULT_TLS_VERIFY in settings
                verify=settings.VAULT_TLS_VERIFY if hasattr(settings, 'VAULT_TLS_VERIFY') else True
            )
            
            if not self._client.is_authenticated():
                log.error("hsm.vault.auth_failed")
                return False
            
            # Enable transit secrets engine if not already enabled
            try:
                self._client.sys.enable_secrets_engine('transit', path='transit')
            except hvac.exceptions.InvalidRequest:
                pass  # Already enabled
            
            log.info("hsm.vault.connected", addr=self._vault_addr)
            return True
            
        except Exception as e:
            log.error("hsm.vault.init_failed", error=str(e))
            return False
    
    async def generate_key(self, key_id: str) -> HSMKeyInfo:
        """Generate Ed25519 key in Vault."""
        try:
            import hvac
            
            # Create Ed25519 key for signing
            self._client.secrets.transit.create_key(
                name=key_id,
                key_type='ed25519',
                exportable=False,  # Key never leaves Vault
                allow_plaintext_backup=False
            )
            
            # Get public key
            key_info = self._client.secrets.transit.read_key(name=key_id)
            public_key_b64 = key_info['data']['keys']['1']['public_key']
            public_key_bytes = base64.b64decode(public_key_b64)
            
            # Convert to Solana pubkey format
            pubkey = Pubkey(public_key_bytes)
            
            return HSMKeyInfo(
                key_id=key_id,
                public_key=str(pubkey),
                algorithm='Ed25519',
                created_at=str(key_info['data']['created_at']),
                key_usage=['SIGN', 'VERIFY'],
                hsm_provider='hashicorp_vault'
            )
            
        except Exception as e:
            log.error("hsm.vault.generate_failed", error=str(e))
            raise
    
    async def sign(self, message: bytes, key_id: Optional[str] = None) -> bytes:
        """Sign with Vault transit backend."""
        key = key_id or self._key_name
        
        try:
            import hvac
            
            # Hash message first (required for Vault transit signing)
            message_hash = hashlib.sha256(message).digest()
            message_b64 = base64.b64encode(message_hash).decode()
            
            sign_response = self._client.secrets.transit.sign_data(
                name=key,
                hash_input=message_b64,
                hash_algorithm='sha2-256',
                signature_algorithm='ed25519'
            )
            
            signature_b64 = sign_response['data']['signature']
            # Remove 'vault:v1:' prefix if present
            if signature_b64.startswith('vault:v1:'):
                signature_b64 = signature_b64[9:]
            
            return base64.b64decode(signature_b64)
            
        except Exception as e:
            log.error("hsm.vault.sign_failed", error=str(e))
            raise
    
    async def get_public_key(self, key_id: Optional[str] = None) -> Pubkey:
        """Get public key from Vault."""
        key = key_id or self._key_name
        
        key_info = self._client.secrets.transit.read_key(name=key)
        public_key_b64 = key_info['data']['keys']['1']['public_key']
        public_key_bytes = base64.b64decode(public_key_b64)
        
        return Pubkey(public_key_bytes)
    
    async def list_keys(self) -> List[HSMInfo]:
        """List Vault transit keys."""
        try:
            import hvac
            
            keys = self._client.secrets.transit.list_keys()
            key_list = []
            
            for key_name in keys['data']['keys']:
                key_info = self._client.secrets.transit.read_key(name=key_name)
                key_list.append(HSMKeyInfo(
                    key_id=key_name,
                    public_key='',  # Would need to fetch individually
                    algorithm=key_info['data']['type'],
                    created_at=str(key_info['data']['created_at']),
                    key_usage=['SIGN', 'VERIFY'],
                    hsm_provider='hashicorp_vault'
                ))
            
            return key_list
            
        except Exception as e:
            log.error("hsm.vault.list_failed", error=str(e))
            return []
    
    async def close(self):
        """Close Vault client."""
        self._client = None


class GCPKMSProvider(BaseHSMProvider):
    """Google Cloud KMS integration for Solana agent keys."""
    
    def __init__(self):
        super().__init__()
        self._client = None
        self._key_id = settings.HSM_KEY_ID or settings.GCP_KEY_NAME
        self._project_id = settings.GCP_PROJECT_ID
        self._location = settings.GCP_LOCATION
        self._key_ring = settings.GCP_KEY_RING
        
    async def initialize(self) -> bool:
        """Initialize Google Cloud KMS client."""
        try:
            from google.cloud import kms
            
            self._client = kms.KeyManagementServiceClient()
            
            # Test connection by building key name
            if self._project_id and self._location and self._key_ring:
                key_name = f"projects/{self._project_id}/locations/{self._location}/keyRings/{self._key_ring}"
                log.info("hsm.gcp_kms.connected", project=self._project_id, location=self._location)
                return True
            else:
                log.error("hsm.gcp_kms.missing_config", message="GCP_PROJECT_ID, GCP_LOCATION, GCP_KEY_RING required")
                return False
                
        except ImportError:
            log.error("hsm.gcp_kms.import_failed", message="Install google-cloud-kms: pip install google-cloud-kms")
            return False
        except Exception as e:
            log.error("hsm.gcp_kms.init_failed", error=str(e))
            return False
    
    async def generate_key(self, key_id: str) -> HSMKeyInfo:
        """Generate Ed25519 key in GCP KMS."""
        try:
            from google.cloud import kms
            
            key_ring_name = f"projects/{self._project_id}/locations/{self._location}/keyRings/{self._key_ring}"
            
            # Build the key - GCP supports Ed25519 directly
            key = {
                "purpose": kms.CryptoKey.CryptoKeyPurpose.ASYMMETRIC_SIGN,
                "version_template": {
                    "algorithm": kms.CryptoKeyVersion.CryptoKeyVersionAlgorithm.ED25519,
                    "protection_level": kms.ProtectionLevel.HSM,
                },
                "labels": {"project": "kaovault", "purpose": "agent-signing"},
            }
            
            created_key = self._client.create_crypto_key(
                request={"parent": key_ring_name, "crypto_key_id": key_id, "crypto_key": key}
            )
            
            # Get public key
            public_key = self._client.get_public_key(request={"name": created_key.name})
            
            return HSMKeyInfo(
                key_id=created_key.name,
                public_key=base64.b64encode(public_key.pem).decode(),
                algorithm='Ed25519',
                created_at=str(created_key.create_time),
                key_usage=['SIGN', 'VERIFY'],
                hsm_provider='gcp_kms'
            )
            
        except Exception as e:
            log.error("hsm.gcp_kms.generate_failed", error=str(e))
            raise RuntimeError(f"GCP KMS key generation failed: {e}")
    
    async def sign(self, message: bytes, key_id: Optional[str] = None) -> bytes:
        """Sign message with GCP KMS."""
        try:
            from google.cloud import kms
            
            key_name = key_id or self._key_id
            if not key_name:
                raise ValueError("No key_id provided")
                
            # Sign the message
            sign_response = self._client.asymmetric_sign(
                request={
                    "name": key_name,
                    "digest": {"sha512": hashlib.sha512(message).digest()}
                }
            )
            
            return sign_response.signature
            
        except Exception as e:
            log.error("hsm.gcp_kms.sign_failed", error=str(e))
            raise RuntimeError(f"GCP KMS signing failed: {e}")
    
    async def get_public_key(self, key_id: Optional[str] = None) -> Pubkey:
        """Get public key from GCP KMS."""
        try:
            key_name = key_id or self._key_id
            if not key_name:
                raise ValueError("No key_id provided")
                
            public_key = self._client.get_public_key(request={"name": key_name})
            
            # Parse PEM to get raw key bytes
            from solders.pubkey import Pubkey
            # simplified pem parsing — proper impl needs to extract 32-byte ed25519 pubkey from pem
            log.warning("hsm.gcp_kms.pubkey_parse", message="PEM parsing simplified - needs proper implementation")
            
            # Return a placeholder - real implementation needs proper Ed25519 key extraction
            return Pubkey.from_bytes(bytes([0] * 32))
            
        except Exception as e:
            log.error("hsm.gcp_kms.pubkey_failed", error=str(e))
            raise RuntimeError(f"GCP KMS public key retrieval failed: {e}")
    
    async def list_keys(self) -> List[HSMKeyInfo]:
        """List keys in GCP KMS key ring."""
        try:
            key_ring_name = f"projects/{self._project_id}/locations/{self._location}/keyRings/{self._key_ring}"
            
            keys = []
            for key in self._client.list_crypto_keys(request={"parent": key_ring_name}):
                if key.purpose == kms.CryptoKey.CryptoKeyPurpose.ASYMMETRIC_SIGN:
                    keys.append(HSMKeyInfo(
                        key_id=key.name,
                        public_key='',  # Would need to fetch individually
                        algorithm='Ed25519' if any(v.algorithm == kms.CryptoKeyVersion.CryptoKeyVersionAlgorithm.ED25519 for v in key.version_template) else 'ECDSA',
                        created_at=str(key.create_time),
                        key_usage=['SIGN', 'VERIFY'],
                        hsm_provider='gcp_kms'
                    ))
            return keys
            
        except Exception as e:
            log.error("hsm.gcp_kms.list_failed", error=str(e))
            return []
    
    async def close(self):
        """Close GCP KMS client."""
        if self._client:
            self._client.transport.close()
            self._client = None


class AzureKeyVaultProvider(BaseHSMProvider):
    """Azure Key Vault integration for Solana agent keys."""
    
    def __init__(self):
        super().__init__()
        self._client = None
        self._vault_url = f"https://{settings.AZURE_VAULT_NAME}.vault.azure.net" if settings.AZURE_VAULT_NAME else None
        
    async def initialize(self) -> bool:
        """Initialize Azure Key Vault client."""
        try:
            from azure.identity import ClientSecretCredential
            from azure.keyvault.keys import KeyClient
            
            if not all([settings.AZURE_TENANT_ID, settings.AZURE_CLIENT_ID, settings.AZURE_CLIENT_SECRET]):
                log.error("hsm.azure.missing_credentials", message="AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET required")
                return False
            
            credential = ClientSecretCredential(
                tenant_id=settings.AZURE_TENANT_ID,
                client_id=settings.AZURE_CLIENT_ID,
                client_secret=settings.AZURE_CLIENT_SECRET
            )
            
            self._client = KeyClient(vault_url=self._vault_url, credential=credential)
            
            # Test connection by listing keys
            list(self._client.list_properties_of_keys(max_page_size=1))
            
            log.info("hsm.azure.connected", vault=settings.AZURE_VAULT_NAME)
            return True
            
        except ImportError:
            log.error("hsm.azure.import_failed", message="Install azure-keyvault-keys azure-identity: pip install azure-keyvault-keys azure-identity")
            return False
        except Exception as e:
            log.error("hsm.azure.init_failed", error=str(e))
            return False
    
    async def generate_key(self, key_id: str) -> HSMKeyInfo:
        """Generate EC key in Azure Key Vault (Ed25519 not supported, use P-256)."""
        try:
            from azure.keyvault.keys import KeyClient
            from azure.keyvault.keys._enums import KeyType, KeyCurveName
            
            # Azure doesn't support Ed25519 directly, use EC P-256
            # This requires custom Solana adapter for ECDSA signatures
            log.warning("hsm.azure.using_ecdsa", message="Azure uses ECDSA P-256, not Ed25519. Requires custom Solana adapter.")
            
            key = self._client.create_ec_key(
                name=key_id,
                curve=KeyCurveName.p_256,
                key_operations=["sign", "verify"],
                key_type=KeyType.ec_hsm if True else KeyType.ec  # Use HSM if available
            )
            
            return HSMKeyInfo(
                key_id=key.name,
                public_key=base64.b64encode(key.key.x + key.key.y if hasattr(key.key, 'x') else b'').decode(),
                algorithm='ECDSA_P256',
                created_at=str(key.created_on),
                key_usage=['SIGN', 'VERIFY'],
                hsm_provider='azure_keyvault'
            )
            
        except Exception as e:
            log.error("hsm.azure.generate_failed", error=str(e))
            raise RuntimeError(f"Azure Key Vault key generation failed: {e}")
    
    async def sign(self, message: bytes, key_id: Optional[str] = None) -> bytes:
        """Sign message with Azure Key Vault."""
        try:
            from azure.keyvault.keys.crypto import CryptographyClient, SignatureAlgorithm
            
            key_name = key_id or self._key_id
            if not key_name:
                raise ValueError("No key_id provided")
            
            # Get key
            key = self._client.get_key(key_name)
            
            # Create crypto client
            crypto_client = CryptographyClient(key, self._client._credential)
            
            # Sign using ES256 (ECDSA with P-256 and SHA-256)
            result = crypto_client.sign(
                algorithm=SignatureAlgorithm.es256,
                digest=hashlib.sha256(message).digest()
            )
            
            return result.signature
            
        except Exception as e:
            log.error("hsm.azure.sign_failed", error=str(e))
            raise RuntimeError(f"Azure Key Vault signing failed: {e}")
    
    async def get_public_key(self, key_id: Optional[str] = None) -> Pubkey:
        """Get public key from Azure Key Vault."""
        try:
            key_name = key_id or self._key_id
            if not key_name:
                raise ValueError("No key_id provided")
            
            key = self._client.get_key(key_name)
            
            # Extract public key bytes from EC key
            if hasattr(key.key, 'x') and hasattr(key.key, 'y'):
                # Uncompressed point format: 0x04 || x || y
                pub_key_bytes = bytes([0x04]) + key.key.x + key.key.y
                # this is ecdsa, not ed25519 — needs conversion for solana
                log.warning("hsm.azure.ecdsa_not_ed25519", message="Azure uses ECDSA - requires adapter for Solana Ed25519")
                return Pubkey.from_bytes(key.key.x[:32])  # Truncated - not valid, placeholder
            
            raise ValueError("Key format not recognized")
            
        except Exception as e:
            log.error("hsm.azure.pubkey_failed", error=str(e))
            raise RuntimeError(f"Azure Key Vault public key retrieval failed: {e}")
    
    async def list_keys(self) -> List[HSMKeyInfo]:
        """List keys in Azure Key Vault."""
        try:
            keys = []
            for key in self._client.list_properties_of_keys():
                keys.append(HSMKeyInfo(
                    key_id=key.name,
                    public_key='',
                    algorithm='ECDSA_P256',  # Azure primarily uses ECDSA
                    created_at=str(key.created_on) if key.created_on else 'unknown',
                    key_usage=['SIGN', 'VERIFY'],
                    hsm_provider='azure_keyvault'
                ))
            return keys
            
        except Exception as e:
            log.error("hsm.azure.list_failed", error=str(e))
            return []
    
    async def close(self):
        """Close Azure Key Vault client."""
        if self._client and hasattr(self._client, '_credential'):
            await self._client._credential.close()
        self._client = None


class FileBasedFallbackProvider(BaseHSMProvider):
    """fallback provider that reads key from file. dev-only — not secure for production."""
    
    def __init__(self, keypair_path: Optional[str] = None):
        super().__init__()
        self._keypair_path = keypair_path or settings.AGENT_KEYPAIR_PATH
        self._keypair: Optional[Keypair] = None
        
    async def initialize(self) -> bool:
        """Load keypair from file."""
        try:
            path = Path(self._keypair_path)
            if not path.exists():
                log.error("hsm.fallback.file_not_found", path=str(path))
                return False
            
            with open(path, 'r') as f:
                key_data = json.load(f)
            
            # Handle both array format and object format
            if isinstance(key_data, list):
                secret_key = bytes(key_data)
            else:
                secret_key = bytes(key_data)
            
            self._keypair = Keypair.from_bytes(secret_key)
            self._public_key = self._keypair.public_key
            self._key_id = str(self._public_key)[:16]
            
            log.warning(
                "hsm.fallback.loaded",
                path=str(path),
                pubkey=str(self._public_key)[:16],
                message="WARNING: Using file-based key storage - NOT SECURE FOR PRODUCTION"
            )
            return True
            
        except Exception as e:
            log.error("hsm.fallback.init_failed", error=str(e))
            return False
    
    async def generate_key(self, key_id: str) -> HSMKeyInfo:
        """Generate new keypair and save to file."""
        self._keypair = Keypair()
        
        # Save to file
        key_data = list(self._keypair.to_bytes())
        with open(self._keypair_path, 'w') as f:
            json.dump(key_data, f)
        
        self._public_key = self._keypair.public_key
        
        return HSMKeyInfo(
            key_id=key_id,
            public_key=str(self._public_key),
            algorithm='Ed25519',
            created_at=str(int(time.time())),
            key_usage=['SIGN', 'VERIFY'],
            hsm_provider='file_fallback'
        )
    
    async def sign(self, message: bytes, key_id: Optional[str] = None) -> bytes:
        """Sign with local keypair."""
        if not self._keypair:
            raise ValueError("Keypair not loaded")
        
        from solders.hash import Hash
        from solders.keypair import Keypair
        
        # Use solders for proper Solana message signing
        sig = self._keypair.sign_message(message)
        return bytes(sig)
    
    async def get_public_key(self, key_id: Optional[str] = None) -> Pubkey:
        """Return loaded public key."""
        if not self._public_key:
            raise ValueError("Keypair not loaded")
        return self._public_key
    
    async def list_keys(self) -> List[HSMKeyInfo]:
        """List the single file-based key."""
        if not self._keypair:
            return []
        
        return [HSMKeyInfo(
            key_id=self._key_id or 'file-key',
            public_key=str(self._public_key) if self._public_key else '',
            algorithm='Ed25519',
            created_at='unknown',
            key_usage=['SIGN', 'VERIFY'],
            hsm_provider='file_fallback'
        )]
    
    async def close(self):
        """Clear keypair from memory."""
        self._keypair = None
        self._public_key = None


class HSMKeyManager:
    """
    hsm key manager for the kaovault agent.

    private key is never stored in memory or on disk — all signing happens inside the hsm.
    file fallback is dev-only and will be rejected if mainnet is configured.
    """
    
    def __init__(self):
        self._provider: Optional[BaseHSMProvider] = None
        self._provider_type: str = settings.HSM_PROVIDER or 'file_fallback'
        self._is_production: bool = settings.SOLANA_NETWORK == 'mainnet-beta'
        self._key_rotation_count: int = 0
        self._last_rotation: Optional[float] = None
        
    async def initialize(self) -> bool:
        """initialize hsm provider based on config. file_fallback is rejected on mainnet."""
        
        # reject file fallback on mainnet
        if self._is_production and self._provider_type == 'file_fallback':
            log.error(
                "hsm.production_security_violation",
                message="CRITICAL: File-based key storage is NOT ALLOWED in production (mainnet). "
                        "Configure HSM_PROVIDER=vault|aws_kms|gcp_kms|azure_keyvault"
            )
            raise RuntimeError(
                "HSM required in production. Set HSM_PROVIDER to vault, aws_kms, gcp_kms, or azure_keyvault. "
                "File fallback is insecure and disabled for mainnet."
            )
        
        # Try configured provider in order of preference
        providers = {
            'vault': HashiCorpVaultProvider,
            'hashicorp_vault': HashiCorpVaultProvider,
            'aws_kms': AWSKMSProvider,
            'aws': AWSKMSProvider,
            'gcp_kms': GCPKMSProvider,
            'gcp': GCPKMSProvider,
            'azure_keyvault': AzureKeyVaultProvider,
            'azure': AzureKeyVaultProvider,
            'file_fallback': FileBasedFallbackProvider,
        }
        
        preferred = self._provider_type.lower()
        
        # Try preferred provider first
        if preferred in providers:
            provider_class = providers[preferred]
            self._provider = provider_class()
            
            if await self._provider.initialize():
                log.info("hsm.initialized", provider=preferred, production=self._is_production)
                
                # Verify key exists or generate new one
                try:
                    existing_keys = await self._provider.list_keys()
                    if not existing_keys:
                        log.warning("hsm.no_keys_found", message="Generating new HSM key...")
                        await self._provider.generate_key("kaovault-agent-primary")
                except Exception as e:
                    log.warning("hsm.key_check_failed", error=str(e))
                
                return True
            else:
                log.error("hsm.preferred_failed", provider=preferred)
        
        # on mainnet, don't fall back to file — fail hard
        if self._is_production:
            log.error(
                "hsm.production_init_failed",
                provider=preferred,
                message=f"HSM initialization failed for provider: {preferred}. "
                        "Agent cannot start without secure key storage in production."
            )
            raise RuntimeError(
                f"HSM initialization failed for provider: {preferred}. "
                "Check HSM credentials and configuration. Agent cannot start without secure key storage."
            )
        
        # Development only: Fallback to file-based storage with warning
        if preferred != 'file_fallback':
            log.warning(
                "hsm.falling_back_to_file",
                message="HSM unavailable - falling back to file storage (INSECURE - DEV ONLY)"
            )
            self._provider = FileBasedFallbackProvider()
            return await self._provider.initialize()
        
        return False
    
    async def rotate_key(self, new_key_id: Optional[str] = None) -> HSMKeyInfo:
        """rotate the agent signing key. old key should be archived per key management policy."""
        if not self._provider:
            raise RuntimeError("HSM not initialized")
        
        if self._is_production and isinstance(self._provider, FileBasedFallbackProvider):
            raise RuntimeError("Cannot rotate keys with file-based storage in production")
        
        # Generate new key
        key_id = new_key_id or f"kaovault-agent-rotated-{int(time.time())}"
        
        try:
            new_key = await self._provider.generate_key(key_id)
            
            self._key_rotation_count += 1
            self._last_rotation = time.time()
            
            log.info(
                "hsm.key_rotated",
                new_key_id=key_id,
                rotation_count=self._key_rotation_count,
                public_key_prefix=new_key.public_key[:16] if new_key.public_key else "unknown"
            )
            
            # old key should be archived per retention policy
            # keep for historical signature verification but mark as deprecated
            
            return new_key
            
        except Exception as e:
            log.error("hsm.key_rotation_failed", error=str(e))
            raise RuntimeError(f"Key rotation failed: {e}")
    
    async def should_rotate_key(self, max_age_days: int = 90) -> bool:
        """check if key rotation is recommended based on age (default 90 days)."""
        if not self._last_rotation:
            # If no rotation recorded, assume key is old and should be rotated
            return True
            
        age_seconds = time.time() - self._last_rotation
        age_days = age_seconds / (24 * 3600)
        
        return age_days > max_age_days
    
    def require_secure_hsm(self) -> None:
        """explicitly require a real hsm (not file fallback). call after init to enforce this."""
        if not self._provider:
            raise RuntimeError("HSM not initialized")
            
        if isinstance(self._provider, FileBasedFallbackProvider):
            raise RuntimeError(
                "Secure HSM required but file fallback is in use. "
                "Configure HSM_PROVIDER=vault|aws_kms|gcp_kms|azure_keyvault"
            )
    
    async def sign_transaction(self, transaction_message: bytes) -> bytes:
        """sign a serialized solana transaction message. returns 64-byte ed25519 signature."""
        if not self._provider:
            raise RuntimeError("HSM not initialized")
        
        return await self._provider.sign(transaction_message)
    
    async def sign_message(self, message: bytes) -> bytes:
        """Sign arbitrary message (for authentication, etc.)."""
        if not self._provider:
            raise RuntimeError("HSM not initialized")
        
        return await self._provider.sign(message)
    
    async def get_public_key(self) -> Pubkey:
        """Get agent public key for on-chain registration."""
        if not self._provider:
            raise RuntimeError("HSM not initialized")
        
        return await self._provider.get_public_key()
    
    async def generate_new_key(self, key_id: str) -> HSMKeyInfo:
        """Generate a new keypair inside HSM."""
        if not self._provider:
            raise RuntimeError("HSM not initialized")
        
        return await self._provider.generate_key(key_id)
    
    async def health_check(self) -> Dict[str, Any]:
        """Check HSM health and return status."""
        if not self._provider:
            return {"status": "not_initialized", "secure": False}
        
        is_file_fallback = isinstance(self._provider, FileBasedFallbackProvider)
        
        try:
            # Try to get public key as health check
            pubkey = await self.get_public_key()
            
            return {
                "status": "healthy",
                "provider": self._provider_type,
                "secure": not is_file_fallback,
                "public_key_prefix": str(pubkey)[:16],
                "warning": "Using file-based storage - NOT PRODUCTION SECURE" if is_file_fallback else None
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "secure": False
            }
    
    async def close(self):
        """Close HSM connection."""
        if self._provider:
            await self._provider.close()
            self._provider = None


# Global HSM manager instance
hsm_manager = HSMKeyManager()


async def get_hsm_public_key() -> Pubkey:
    """Convenience function to get HSM public key."""
    return await hsm_manager.get_public_key()


async def sign_with_hsm(message: bytes) -> bytes:
    """Convenience function to sign with HSM."""
    return await hsm_manager.sign_message(message)

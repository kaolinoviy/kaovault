export type Lang = "en" | "ru" | "kz";

export const translations = {
  en: {
    nav: {
      vault: "vault",
      logs: "logs",
      src: "src",
      network: "network",
    },
    hero: {
      badge: "Solana Mainnet  ·  v2.1.0-stable  ·  inference: online",
      h1: "Capital,",
      h2: "deployed by",
      h3: "machine logic.",
      sub: "Deposit SOL. Every 15 minutes, a trained ML ensemble reads Pyth oracle feeds and issues a rebalancing decision across Marinade, marginfi, and Jupiter. That decision — including model confidence and allocation targets — is hashed and committed to Solana before a single lamport moves.",
      ctaOpen: "Open vault",
      ctaVerify: "Verify program",
      metrics: {
        cycle: "AI cycle",
        cycleVal: "15 min",
        fee: "Fee model",
        feeVal: "10% on profit",
        custody: "Custody",
        custodyVal: "Non-custodial",
        engine: "AI engine",
        engineVal: "Online",
      },
      terminal: {
        title: "agent.log",
        allocationTitle: "current allocation target",
        cycleLabel: "cycle: 15 min",
      },
    },
    protocols: {
      sectionLabel: "protocol health",
    },
    pipeline: {
      sectionLabel: "execution pipeline",
      h2a: "Four steps.",
      h2b: "Every one, on-chain.",
      steps: [
        {
          step: "01",
          label: "Deposit",
          desc: "SOL enters a non-custodial on-chain program. No lockup, no intermediary. Withdrawal access is unrestricted — enforced at the contract level.",
        },
        {
          step: "02",
          label: "Analyze",
          desc: "Every 15 minutes: Pyth oracle feeds are read, APY spreads are evaluated across Marinade, marginfi, and Jupiter. The ensemble model produces an allocation vector.",
        },
        {
          step: "03",
          label: "Commit",
          desc: "Allocation targets, model confidence score, and LLM reasoning context are hashed and written to Solana. Capital does not move until this record is confirmed.",
        },
        {
          step: "04",
          label: "Execute",
          desc: "Capital is repositioned across protocols, yield is harvested, and rewards are compounded. Rust-enforced circuit breakers halt all activity on drawdown breach.",
        },
      ],
    },
    architecture: {
      sectionLabel: "under the hood",
      h2: "The stack, examined.",
      items: [
        {
          title: "Adaptive rebalancing engine",
          desc: "HGB + MPT ensemble trained on Solana yield history. Each cycle, the model recalculates allocation targets using a Modified Sharpe metric weighted by real-time protocol volatility and utilization.",
        },
        {
          title: "Contract-enforced circuit breakers",
          desc: "Drawdown thresholds are validated in native Rust before any transfer executes. On breach, the program routes all remaining capital to Marinade liquid staking and suspends trading until conditions normalize.",
        },
        {
          title: "On-chain decision trail",
          desc: "Each inference output — confidence score, allocation vector, reasoning context — is SHA-256 hashed and submitted to Solana before execution. Extended detail is pinned to IPFS.",
        },
        {
          title: "LLM reasoning layer",
          desc: "Claude 3 Haiku produces a plain-language explanation for each rebalancing decision. Visible in your dashboard. The LLM explains — it does not control capital.",
        },
      ],
      compTitle: "kaoVault vs. static defi",
      tableHeaders: ["Feature", "kaoVault", "Static DeFi"],
      tableRows: [
        ["Rebalancing", "Autonomous, 15-min cycle", "Manual only"],
        ["Drawdown protection", "Rust-enforced in contract", "None"],
        ["Decision audit", "On-chain hash + IPFS", "Not available"],
        ["Auto-compound", "Every cycle", "Manual harvest"],
        ["Fee model", "10% on profit only", "Variable / opaque"],
        ["Custody", "Non-custodial", "Varies"],
        ["AI transparency", "LLM explanation, on-chain", "None"],
      ],
    },
    properties: {
      sectionLabel: "protocol properties",
      h2: "What this system guarantees.",
      items: [
        {
          label: "On-chain audit trail",
          desc: "Every AI inference output is hashed and committed to Solana before capital moves. The complete decision history is public, immutable, and independently verifiable.",
        },
        {
          label: "Non-custodial by design",
          desc: "Assets are held by the on-chain program — not kaoVault, not a multisig. You hold the keys. Withdrawal is unrestricted and enforced at contract level.",
        },
        {
          label: "Multi-protocol yield routing",
          desc: "The ML engine continuously compares live APY across Marinade staking, marginfi lending, and Jupiter swap routes. Capital follows the highest risk-adjusted return.",
        },
        {
          label: "Drawdown protection",
          desc: "If cumulative loss exceeds the configured threshold, the Rust program halts all protocol activity and moves capital to Marinade liquid staking. No AI override possible.",
        },
      ],
    },
    cta: {
      statusLabel: "protocol online  ·  agent active",
      h3a: "Your vault is ready.",
      h3b: "Connect wallet. Set profile. Deploy.",
      sub: "The system handles continuous rebalancing, yield compounding, and risk monitoring. You configure the vault once — the protocol runs the rest.",
      ctaOpen: "Open vault",
      ctaLogs: "View logs",
      openSource: "Fully open source",
      openSourceDesc: "Vault program, inference agent, and this frontend are all public on GitHub. The deployed program ID is verifiable on Solana Explorer at any time.",
      transparency: "Zero opacity",
      transparencyDesc: "Every allocation decision, protocol interaction, fee deduction, and circuit breaker event is recorded on-chain and visible in the activity feed. No off-chain state.",
      github: "GitHub",
      explorer: "Explorer",
    },
    footer: {
      tagline: "ML-driven yield allocation on Solana. Non-custodial. Every decision committed on-chain before execution.",
      protocol: "Protocol",
      developers: "Developers",
      legal: "Legal",
      terms: "Terms",
      privacy: "Privacy",
      copyright: "All decisions recorded on-chain",
      badges: "non-custodial · transparent · autonomous",
      contract: "Contract",
    },
    companion: {
      label: "kv_agent",
      messages: {
        idle: ["standing by", "all systems nominal", "waiting for cycle"],
        happy: ["agent active", "vault online", "protocols responding"],
        thinking: ["scanning yields", "running inference", "model evaluating"],
        alert: ["elevated risk", "volatility detected", "circuit watch"],
        glitch: ["signal fault", "stack corrupted", "recovering..."],
        monitoring: ["feeds live", "pyth connected", "watching spreads"],
        profit: ["yield positive", "rebalance success", "compounding"],
        loss: ["drawdown active", "safe mode engaged", "protecting funds"],
      },
    },
  },

  ru: {
    nav: {
      vault: "хранилище",
      logs: "журнал",
      src: "код",
      network: "сеть",
    },
    hero: {
      badge: "Solana Mainnet  ·  v2.1.0-stable  ·  инференс: онлайн",
      h1: "Капитал,",
      h2: "управляемый",
      h3: "машинной логикой.",
      sub: "kaoVault распределяет депонированный SOL между Marinade, marginfi и Jupiter с помощью цикла ML-вывода в реальном времени. Каждое решение о ребалансировке хэшируется и записывается в Solana до движения капитала — создавая защищённый от подделки, публично проверяемый след решений.",
      ctaOpen: "Открыть хранилище",
      ctaVerify: "Проверить on-chain",
      metrics: {
        cycle: "Цикл ИИ",
        cycleVal: "15 мин",
        fee: "Модель сборов",
        feeVal: "10% с прибыли",
        custody: "Хранение",
        custodyVal: "Некастодиальное",
        engine: "Движок ИИ",
        engineVal: "В сети",
      },
      terminal: {
        title: "agent.log",
        allocationTitle: "текущая цель распределения",
        cycleLabel: "цикл: 15 мин",
      },
    },
    protocols: {
      sectionLabel: "состояние протоколов",
    },
    pipeline: {
      sectionLabel: "конвейер исполнения",
      h2a: "Четыре шага.",
      h2b: "Каждый — on-chain.",
      steps: [
        {
          step: "01",
          label: "Депозит",
          desc: "SOL поступает в некастодиальное on-chain хранилище. Без периода блокировки и посредников. Вы сохраняете право на вывод средств в любое время.",
        },
        {
          step: "02",
          label: "Анализ",
          desc: "Каждые 15 минут движок ML считывает фиды оракула Pyth и оценивает доходность в реальном времени по всем интегрированным протоколам.",
        },
        {
          step: "03",
          label: "Фиксация",
          desc: "Решение об аллокации — включая оценку уверенности модели — хэшируется и записывается в Solana до движения любого капитала.",
        },
        {
          step: "04",
          label: "Исполнение",
          desc: "Капитал перераспределяется, доходность собирается, награды автоматически реинвестируются. Автоматические выключатели контролируют просадки.",
        },
      ],
    },
    architecture: {
      sectionLabel: "под капотом",
      h2: "Как это построено.",
      items: [
        {
          title: "Адаптивный движок ребалансировки",
          desc: "Ансамбль HGB+MPT, обученный на истории доходности Solana, оценивает метрики протоколов в каждом цикле. Цели аллокации пересчитываются с использованием модифицированной метрики Шарпа, взвешенной по волатильности в реальном времени.",
        },
        {
          title: "Автоматические выключатели на уровне контракта",
          desc: "Пороги просадки проверяются на нативном Rust до выполнения любого трансфера. При нарушении программа останавливает всю торговую активность и переводит оставшийся капитал в ликвидный стекинг до нормализации условий.",
        },
        {
          title: "On-chain след решений",
          desc: "Каждый вывод модели — уверенность, цели аллокации и контекст рассуждений — хэшируется и передаётся в Solana до исполнения. Детальные данные хранятся через IPFS.",
        },
        {
          title: "Слой рассуждений LLM",
          desc: "Claude 3 Haiku генерирует понятное человеку объяснение каждого решения о ребалансировке, видимое в вашем дашборде. LLM объясняет — не управляет капиталом.",
        },
      ],
      compTitle: "kaoVault против статического DeFi",
      tableHeaders: ["Функция", "kaoVault", "Статический DeFi"],
      tableRows: [
        ["Ребалансировка", "Автономная, цикл 15 мин", "Только вручную"],
        ["Защита от просадки", "Rust-контракт, принудительно", "Отсутствует"],
        ["Аудит решений", "On-chain хэш + IPFS", "Недоступно"],
        ["Авто-реинвестирование", "Каждый цикл", "Ручной сбор"],
        ["Модель сборов", "10% только с прибыли", "Переменная / непрозрачная"],
        ["Хранение", "Некастодиальное", "Варьируется"],
        ["Прозрачность ИИ", "Объяснение LLM, on-chain", "Отсутствует"],
      ],
    },
    properties: {
      sectionLabel: "свойства протокола",
      h2: "Создан для реального использования.",
      items: [
        {
          label: "On-chain след аудита",
          desc: "Каждое решение ИИ хэшируется и фиксируется в Solana до движения капитала. Публично проверяемо в любое время.",
        },
        {
          label: "Некастодиальное хранение",
          desc: "Активы держит программа хранилища, а не kaoVault. Вы сохраняете полный доступ к выводу средств в любое время.",
        },
        {
          label: "Доходность мультипротокола",
          desc: "Marinade, marginfi и Jupiter — три источника дохода, управляемые через единый интерфейс хранилища.",
        },
        {
          label: "Защита от просадки",
          desc: "Автоматические выключатели на уровне контракта останавливают торговлю при достижении порогов просадки. Принудительно на Rust.",
        },
      ],
    },
    cta: {
      statusLabel: "протокол онлайн · агент активен",
      h3a: "Хранилище готово.",
      h3b: "Кошелёк. Профиль. Запуск.",
      sub: "Подключите кошелёк Solana, инициализируйте хранилище, установите профиль риска. kaoVault делает всё остальное — непрерывно, прозрачно, on-chain.",
      ctaOpen: "Открыть хранилище",
      ctaLogs: "Смотреть журнал",
      openSource: "Открытый исходный код",
      openSourceDesc: "Программа хранилища, ИИ-агент и фронтенд — всё в открытом доступе. Идентификатор on-chain программы верифицируем в Solana Explorer.",
      transparency: "Прозрачность протокола",
      transparencyDesc: "Каждый цикл решений, изменение аллокации и вычет комиссии — зарегистрированы и видны в ленте активности. Никаких скрытых операций.",
      github: "GitHub",
      explorer: "Explorer",
    },
    footer: {
      tagline: "Автономный доход на Solana. Без хранения. Без посредников. ИИ распределяет — чейн фиксирует.",
      protocol: "Протокол",
      developers: "Разработчикам",
      legal: "Правовая информация",
      terms: "Условия",
      privacy: "Конфиденциальность",
      copyright: "Все решения записаны on-chain",
      badges: "некастодиальный · прозрачный · автономный",
      contract: "Контракт",
    },
    companion: {
      label: "kv_агент",
      messages: {
        idle: ["в режиме ожидания", "все системы в норме", "ожидание цикла"],
        happy: ["агент активен", "хранилище онлайн", "протоколы отвечают"],
        thinking: ["сканирование доходности", "запуск вывода", "модель оценивает"],
        alert: ["повышенный риск", "обнаружена волатильность", "мониторинг автовыключателя"],
        glitch: ["сигнал нарушен", "стек повреждён", "восстановление..."],
        monitoring: ["фиды активны", "pyth подключён", "мониторинг спредов"],
        profit: ["доходность положительная", "ребалансировка успешна", "реинвестирование"],
        loss: ["просадка активна", "безопасный режим", "защита средств"],
      },
    },
  },

  kz: {
    nav: {
      vault: "қойма",
      logs: "журнал",
      src: "код",
      network: "желі",
    },
    hero: {
      badge: "Solana Mainnet  ·  v2.1.0-stable  ·  инференс: онлайн",
      h1: "машина логикасы",
      h2: "басқаратын",
      h3: "капитал.",
      sub: "kaoVault депозитке салынған SOL-ды Marinade, marginfi және Jupiter арасында нақты уақыттағы ML шығарым циклі арқылы бөлістіреді. Әрбір қайта теңестіру шешімі капитал қозғалысынан бұрын Solana-да хэштеліп жазылады — бұзуға шыдамды, жалпыға ашық тексерілетін шешімдер ізін қалыптастырады.",
      ctaOpen: "Қойманы ашу",
      ctaVerify: "On-chain тексеру",
      metrics: {
        cycle: "ЖИ циклі",
        cycleVal: "15 мин",
        fee: "Комиссия моделі",
        feeVal: "Пайданың 10%",
        custody: "Сақтау",
        custodyVal: "Кастодиалды емес",
        engine: "ЖИ қозғалтқышы",
        engineVal: "Желіде",
      },
      terminal: {
        title: "agent.log",
        allocationTitle: "ағымдағы бөлу мақсаты",
        cycleLabel: "цикл: 15 мин",
      },
    },
    protocols: {
      sectionLabel: "протокол күйі",
    },
    pipeline: {
      sectionLabel: "орындау конвейері",
      h2a: "Төрт қадам.",
      h2b: "Барлығы — on-chain.",
      steps: [
        {
          step: "01",
          label: "Депозит",
          desc: "SOL кастодиалды емес on-chain қоймаға түседі. Бұғаттау мерзімі жоқ, делдал жоқ. Сіз қаражатты кез келген уақытта шығара аласыз.",
        },
        {
          step: "02",
          label: "Талдау",
          desc: "Әр 15 минут сайын ML қозғалтқышы Pyth оракул деректерін оқып, барлық интеграцияланған протоколдар бойынша нақты уақыттағы кірісті бағалайды.",
        },
        {
          step: "03",
          label: "Бекіту",
          desc: "Бөлу шешімі — модельдің сенімділік баллын қоса — кез келген капитал қозғалысынан бұрын Solana-да хэштеліп бекітіледі.",
        },
        {
          step: "04",
          label: "Орындау",
          desc: "Капитал қайта орналастырылады, кіріс жиналады, сыйақылар автоматты түрде реинвестицияланады. Автоматты ажыратқыштар кемулерді бақылайды.",
        },
      ],
    },
    architecture: {
      sectionLabel: "астарында не бар",
      h2: "Жүйенің құрылысы.",
      items: [
        {
          title: "Бейімделгіш теңестіру қозғалтқышы",
          desc: "Solana кіріс тарихы бойынша үйретілген HGB+MPT жиынтығы әр циклде протокол метрикаларын бағалайды. Бөлу мақсаттары нақты уақыттағы волатильтілікпен өлшенген модифицирленген Шарп метрикасы арқылы қайта есептеледі.",
        },
        {
          title: "Контрактідегі автоматты ажыратқыштар",
          desc: "Кему шектері кез келген трансфер алдында нативті Rust-та тексеріледі. Бұзылған жағдайда бағдарлама барлық сауда белсенділігін тоқтатып, жағдай қалыпқа келгенше қалған капиталды өтімді стейкингке бағыттайды.",
        },
        {
          title: "On-chain шешімдер ізі",
          desc: "Әрбір модель шығысы — сенімділік, бөлу мақсаттары және пайымдау контексті — орындаудан бұрын Solana-ға жіберіліп хэштеледі. Егжей-тегжейлі деректер IPFS арқылы сақталады.",
        },
        {
          title: "LLM пайымдау қабаты",
          desc: "Claude 3 Haiku әрбір теңестіру шешіміне арналған түсінікті адамдар оқитын түсіндірме жасайды, бұл сіздің бақылау тақтаңызда көрінеді. LLM түсіндіреді — капиталды басқармайды.",
        },
      ],
      compTitle: "kaoVault статикалық DeFi-ге қарсы",
      tableHeaders: ["Функция", "kaoVault", "Статикалық DeFi"],
      tableRows: [
        ["Теңестіру", "Автономды, 15 мин цикл", "Тек қолмен"],
        ["Кемуден қорғау", "Rust контрактісі, мәжбүрлі", "Жоқ"],
        ["Шешімдер аудиті", "On-chain хэш + IPFS", "Қол жетімді емес"],
        ["Авто-реинвестиция", "Әр цикл", "Қолмен жинау"],
        ["Комиссия моделі", "Тек пайданың 10%", "Айнымалы / мөлдір емес"],
        ["Сақтау", "Кастодиалды емес", "Әр түрлі"],
        ["ЖИ мөлдірлігі", "LLM түсіндірмесі, on-chain", "Жоқ"],
      ],
    },
    properties: {
      sectionLabel: "протокол қасиеттері",
      h2: "Нақты пайдалану үшін жасалған.",
      items: [
        {
          label: "On-chain аудит ізі",
          desc: "Әрбір ЖИ шешімі капитал қозғалысынан бұрын Solana-да хэштеліп бекітіледі. Кез келген уақытта жалпыға қолжетімді тексеру мүмкіндігі бар.",
        },
        {
          label: "Кастодиалды емес сақтау",
          desc: "Активтерді kaoVault емес, қойма бағдарламасы ұстайды. Сіз қаражатты кез келген уақытта шығара аласыз.",
        },
        {
          label: "Мультипротокол кірісі",
          desc: "Marinade, marginfi және Jupiter — бір қойма интерфейсі арқылы басқарылатын үш кіріс көзі.",
        },
        {
          label: "Кемуден қорғау",
          desc: "Контрактідегі автоматты ажыратқыштар кему шектеріне жеткенде сауданы тоқтатады. Rust-та мәжбүрлі орындалады.",
        },
      ],
    },
    cta: {
      statusLabel: "протокол онлайн · агент белсенді",
      h3a: "Қойма дайын.",
      h3b: "Әмиян. Профиль. Іске қос.",
      sub: "Solana әмиянын қосыңыз, қойманы іске қосыңыз, тәуекел профилін орнатыңыз. kaoVault қалғанын өзі жасайды — үздіксіз, мөлдір, on-chain.",
      ctaOpen: "Қойманы ашу",
      ctaLogs: "Журналды қарау",
      openSource: "Ашық бастапқы код",
      openSourceDesc: "Қойма бағдарламасы, ЖИ-агенті және фронтенд — барлығы жалпыға ашық. On-chain бағдарлама идентификаторын Solana Explorer-де тексеруге болады.",
      transparency: "Протокол мөлдірлігі",
      transparencyDesc: "Әрбір шешім циклі, бөлу өзгерісі және комиссия шегерімі — белсенділік лентасында тіркеліп көрінеді. Жасырын операциялар жоқ.",
      github: "GitHub",
      explorer: "Explorer",
    },
    footer: {
      tagline: "Solana-дағы автономды vault протоколы. Толық on-chain мөлдірлікпен ЖИ-дан басқарылатын капитал бөлу.",
      protocol: "Протокол",
      developers: "Әзірлеушілерге",
      legal: "Заңдық ақпарат",
      terms: "Шарттар",
      privacy: "Құпиялылық",
      copyright: "Барлық шешімдер on-chain тіркелген",
      badges: "кастодиалды емес · мөлдір · автономды",
      contract: "Контракт",
    },
    companion: {
      label: "kv_агент",
      messages: {
        idle: ["күту режимінде", "барлық жүйелер қалыпты", "цикл күтілуде"],
        happy: ["агент белсенді", "қойма желіде", "протоколдар жауап береді"],
        thinking: ["кіріс сканерленуде", "модель іске қосылды", "модель бағалауда"],
        alert: ["тәуекел жоғары", "волатильтілік анықталды", "ажыратқыш бақылауда"],
        glitch: ["сигнал бұзылды", "стек зақымдалды", "қалпына келтіру..."],
        monitoring: ["деректер тікелей", "pyth қосылды", "спредтер бақылануда"],
        profit: ["кіріс оң", "теңестіру сәтті", "реинвестиция"],
        loss: ["кему белсенді", "қауіпсіз режим", "қаражат қорғалуда"],
      },
    },
  },
} as const;

export interface TranslationKey {
  nav: { readonly vault: string; readonly logs: string; readonly src: string; readonly network: string };
  hero: {
    readonly badge: string; readonly h1: string; readonly h2: string; readonly h3: string; readonly sub: string;
    readonly ctaOpen: string; readonly ctaVerify: string;
    readonly metrics: { readonly cycle: string; readonly cycleVal: string; readonly fee: string; readonly feeVal: string; readonly custody: string; readonly custodyVal: string; readonly engine: string; readonly engineVal: string };
    readonly terminal: { readonly title: string; readonly allocationTitle: string; readonly cycleLabel: string };
  };
  protocols: { readonly sectionLabel: string };
  pipeline: {
    readonly sectionLabel: string; readonly h2a: string; readonly h2b: string;
    readonly steps: ReadonlyArray<{ readonly step: string; readonly label: string; readonly desc: string }>;
  };
  architecture: {
    readonly sectionLabel: string; readonly h2: string;
    readonly items: ReadonlyArray<{ readonly title: string; readonly desc: string }>;
    readonly compTitle: string; readonly tableHeaders: ReadonlyArray<string>; readonly tableRows: ReadonlyArray<ReadonlyArray<string>>;
  };
  properties: {
    readonly sectionLabel: string; readonly h2: string;
    readonly items: ReadonlyArray<{ readonly label: string; readonly desc: string }>;
  };
  cta: {
    readonly statusLabel: string; readonly h3a: string; readonly h3b: string; readonly sub: string;
    readonly ctaOpen: string; readonly ctaLogs: string;
    readonly openSource: string; readonly openSourceDesc: string;
    readonly transparency: string; readonly transparencyDesc: string;
    readonly github: string; readonly explorer: string;
  };
  footer: {
    readonly tagline: string; readonly protocol: string; readonly developers: string; readonly legal: string;
    readonly terms: string; readonly privacy: string; readonly copyright: string; readonly badges: string;
    readonly contract: string;
  };
  companion: {
    readonly label: string;
    readonly messages: Record<string, ReadonlyArray<string>>;
  };
}

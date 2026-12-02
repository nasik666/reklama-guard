// Строки интерфейса. Русский и узбекский (латиница) пишутся вручную; узбекская кириллица получается
// транслитерацией из латиницы (latToCyr). Узбекские формулировки нужно проверить носителю языка.

export type Lang = "ru" | "uz" | "uzc";

const ru = {
  brandSubtitle: "Мониторинг рекламы · Закон «О рекламе» ЗРУ-776",
  banner:
    "Прототип для хакатона. Решение о нарушении принимает инспектор — система только находит признаки и доказательства.",
  nav: { feed: "Лента", dashboard: "Аналитика", links: "Связи нарушителей", sources: "Источники", users: "Пользователи" },
  auth: {
    title: "Вход в кабинет инспектора",
    username: "Логин",
    password: "Пароль",
    submit: "Войти",
    wrong: "Неверный логин или пароль",
    tooMany: "Слишком много попыток — подождите 5 минут",
    logout: "Выйти",
    role: { chief: "Начальник", inspector: "Инспектор" } as Record<string, string>,
  },
  common: {
    loading: "Загрузка…",
    error: "Не удалось загрузить данные",
    back: "← Назад",
    notFound: "Страница не найдена",
    more: "Показать ещё",
    articles: (a: number[]) => `ст. ${a.join(", ")}`,
    risk: "Риск",
    priority: "Приоритет",
    views: (n: number) => `${n.toLocaleString("ru-RU")} просм.`,
    complaints: (n: number) => `жалоб: ${n}`,
    channel: "Канал",
    date: "Дата",
    copy: "Копировать",
    copied: "Скопировано",
    showTable: "Показать таблицей",
    openOriginal: "Открыть оригинал",
  },
  status: { violation: "Признаки нарушения", review: "На проверку", clean: "Нарушений не выявлено" },
  state: { new: "Новые", confirmed: "Подтверждены", rejected: "Отклонены", expert: "На экспертизе", all: "Все" },
  origin: { monitoring: "Мониторинг", complaint: "Жалоба" },
  layer: { rules: "правила", ml: "ML", llm: "AI-юрист" },
  feed: {
    tabs: { found: "Найдено", checked: "Проверено AI", complaints: "Жалобы", expert: "На экспертизе", confirmed: "Подтверждено", rejected: "Отклонено", all: "Все посты" } as Record<string, string>,
    source: "Источник",
    allSources: "Все источники",
    search: "Поиск по тексту",
    onlyAds: "Только похожее на рекламу",
    prelim: "предварительно, без AI",
    checkAi: "Проверить AI-юристом",
    checking: "AI-юрист проверяет… 10–30 секунд, видео — до 2 минут",
    open: "Открыть кейс",
    view: "Посмотреть",
    dupOf: (id: number) => `Копия кейса №${id}`,
    contactOf: (id: number) => `Тот же контакт, что в кейсе №${id}`,
    copies: (n: number, ch: number) => `Ещё ${n} ${n === 1 ? "копия" : n < 5 ? "копии" : "копий"}` + (ch > 1 ? ` в ${ch} каналах` : ""),
    empty: "Здесь пока пусто",
    found: (n: number) => `Найдено: ${n}`,
    ai: (used: number, limit: number) => `AI-разборов сегодня: ${used} из ${limit}`,
    limit: "Дневной лимит AI-разборов исчерпан — обратитесь к начальнику",
    kind: { telegram: "Telegram", web: "Сайт", rss: "RSS", complaint: "Жалоба" } as Record<string, string>,
    hint: "Сборщик круглосуточно обходит источники. Пост можно посмотреть бесплатно; AI-юрист проверяет его по кнопке «Проверить AI-юристом».",
  },
  post: {
    title: "Пост из ленты",
    notChecked: "AI-юрист этот пост ещё не проверял",
    prelim: "Предварительная оценка (правила + ML, без AI)",
    prelimHint: "Бесплатная автоматическая оценка. Окончательные признаки, статьи и объяснение даёт AI-юрист.",
    prelimClean: "Предварительная оценка признаков нарушения не нашла",
    dupBanner: (id: number) => `Эта реклама уже разбиралась — кейс №${id}`,
    dupHint: "Копия текста уже проверенной рекламы: решение можно посмотреть в кейсе, повторный AI-разбор не обязателен.",
    contactBanner: (id: number, v: string) => `Тот же контакт (${v}), что в кейсе №${id}`,
    copiesTitle: "Копии этой рекламы",
    contacts: "Контакты рекламодателя",
    elsewhere: (n: number) => `ещё в ${n} пост.`,
    openCase: "Открыть кейс",
    videoHint: "Видео скачивается при нажатии ▶",
    unchecked: "AI ещё не смотрел этот файл — скрыт на случай недопустимого контента",
  },
  card: {
    title: (id: number) => `Кейс №${id}`,
    post: "Текст рекламы",
    aiVerdict: "Вывод AI-юриста",
    violations: "Выявленные признаки",
    evidence: "Доказательства",
    layers: "Вклад слоёв",
    model: "Модель",
    lawVersion: "Версия текста закона",
    analyzedAt: "Проанализировано",
    decision: "Решение инспектора",
    note: "Комментарий",
    categories: "Категории нарушения",
    confirm: "Подтвердить нарушение",
    reject: "Отклонить",
    expert: "На экспертизу",
    reopen: "Вернуть в очередь",
    decidedBy: (who: string, when: string) => `Решение: ${who}, ${when}`,
    needName: "Укажите имя инспектора вверху страницы",
    warning: "Черновик предупреждения",
    warningHint: "Доступно после подтверждения. Черновик готовит AI, проверяет и подписывает инспектор.",
    generate: "Сформировать",
    generating: "Готовлю черновик, около 30 секунд…",
    contacts: "Контакты рекламодателя",
    contactsEmpty: "Контактов в тексте нет",
    alsoIn: (n: number) => `ещё в ${n} пост.`,
    sameText: "Тот же текст в других каналах",
    audit: "Журнал действий",
    notAd: "AI-юрист считает, что это не реклама",
    ownPage:
      "Похоже на собственный канал или страницу продавца (ст. 2 п. 9). Акции и утверждения об ассортименте здесь не считаются рекламой. Цены в валюте остаются нарушением, а рискованные темы (лекарства, финансы, запрещённые товары) — на проверку инспектора.",
    errors: "Предупреждения анализа",
    media: { image: "Приложенное изображение", video: "Приложенное видео" },
    mediaText: "Текст ниже распознан с изображения или видео (вместе с подписью)",
    openFile: "Открыть файл",
    sensitive: "Чувствительный контент: нагота, насилие или шокирующие сцены. Скрыто по умолчанию.",
    show: "Показать",
    delete: "Удалить кейс",
    deleteConfirm: "Удалить кейс без возможности восстановления? В журнале останется только запись об удалении.",
    deleteReason: { spam: "Спам или троллинг", inappropriate: "Недопустимый контент", duplicate: "Дубль", test: "Тест", other: "Другое" },
  },
  dash: {
    collected: "Собрано постов",
    collectedHint: (n: number) => `${n} источников, сбор 24/7`,
    adLike: "Похоже на рекламу",
    adLikeHint: "бесплатный отбор: правила + ML",
    reviewed: "Разобрано AI-юристом",
    reviewedHint: "AI запускается, когда инспектор открывает пост",
    costHint: (usd: string, n: number) => "≈ $" + usd + ` за разбор (замер по ${n})`,
    decided: "Решение инспектора",
    decidedHint: (c: number, r: number, e: number) => `подтверждено ${c} · отклонено ${r} · экспертиза ${e}`,
    precisionHint: (p: number) => `доля подтверждённых ${p}%`,
    statusTitle: "Где что сейчас",
    statusSubtitle: (n: number) => `${n} постов, похожих на рекламу`,
    untouched: "Не тронуто",
    untouchedHint: "только автоматическая оценка",
    waiting: "Ждёт решения",
    waitingHint: "AI разобрал, инспектор ещё не решил",
    decidedState: "Решение принято",
    decidedStateHint: "подтверждено, отклонено или на экспертизе",
    open: "Открыть",
    byCategory: "Кейсы по категориям",
    byDay: "Найдено рекламы по дням",
    byChannel: "Каналы",
    casesCol: "Кейсы",
    postsCol: "Постов",
    adsCol: "Похоже на рекламу",
    reviewedCol: "Разобрано AI",
    waitingCol: "Ждёт решения",
    decidedCol: "Решено",
    dayCol: "День",
    categoryCol: "Категория",
    complaintsRow: "Жалобы через бота",
    noData: "Данных пока нет — запустите мониторинг",
  },
  links: {
    title: "Связи нарушителей",
    subtitle: "Один телефон, бот или сайт в рекламе разных каналов — скорее всего, один рекламодатель.",
    kind: { phone: "Телефон", telegram: "Telegram", instagram: "Instagram", domain: "Сайт" },
    contact: "Контакт",
    channels: "Каналов",
    posts: "Постов",
    cases: "Кейсов",
    empty: "Пока нет контактов, которые встречаются в нескольких каналах",
  },
  sources: {
    title: "Источники мониторинга",
    hint: "Публичные Telegram-каналы, страницы сайтов и RSS-ленты. Сборщик обходит их по расписанию, без аккаунта.",
    kind: { telegram: "Telegram-канал", web: "Страница сайта", rss: "RSS-лента" } as Record<string, string>,
    target: "Канал или адрес",
    targetPh: "@channel или https://…",
    name: "Название",
    interval: "Интервал, мин",
    add: "Добавить",
    run: "Обойти сейчас",
    pause: "Пауза",
    resume: "Включить",
    remove: "Удалить",
    lastRun: "Последний обход",
    status: "Статус",
    posts: "Постов",
    adLike: "Похоже на рекламу",
    never: "ещё не обходился",
    paused: "на паузе",
    confirmDelete: "Удалить источник? Уже собранные посты останутся.",
    readOnly: "Изменять источники может только начальник.",
  },
  users: {
    title: "Пользователи",
    username: "Логин",
    fullName: "ФИО",
    role: "Роль",
    password: "Пароль (от 8 символов)",
    add: "Добавить",
    disabled: "отключён",
    disable: "Отключить",
    enable: "Включить",
    resetPassword: "Сменить пароль",
    newPassword: "Новый пароль (от 8 символов):",
    makeChief: "Сделать начальником",
    makeInspector: "Сделать инспектором",
    created: "Создан",
    you: "это вы",
  },
  audit: {
    case_created: "Кейс создан системой",
    case_reanalyzed: "Повторный анализ",
    complaint_added: "Добавлена жалоба гражданина",
    decision_confirm: "Нарушение подтверждено",
    decision_reject: "Кейс отклонён",
    decision_expert: "Отправлено на экспертизу",
    decision_reopen: "Возвращено в очередь",
    warning_drafted: "Сформирован черновик предупреждения",
  } as Record<string, string>,
};

export type Strings = typeof ru;

const uz: Strings = {
  brandSubtitle: "Reklama monitoringi · «Reklama to'g'risida»gi Qonun O'RQ-776",
  banner:
    "Xakaton uchun prototip. Qoidabuzarlik haqidagi qarorni inspektor qabul qiladi — tizim faqat belgilar va dalillarni topadi.",
  nav: { feed: "Lenta", dashboard: "Tahlil", links: "Qoidabuzarlar aloqalari", sources: "Manbalar", users: "Foydalanuvchilar" },
  auth: {
    title: "Inspektor kabinetiga kirish",
    username: "Login",
    password: "Parol",
    submit: "Kirish",
    wrong: "Login yoki parol noto'g'ri",
    tooMany: "Urinishlar juda ko'p — 5 daqiqa kuting",
    logout: "Chiqish",
    role: { chief: "Rahbar", inspector: "Inspektor" } as Record<string, string>,
  },
  common: {
    loading: "Yuklanmoqda…",
    error: "Ma'lumotlarni yuklab bo'lmadi",
    back: "← Orqaga",
    notFound: "Sahifa topilmadi",
    more: "Yana ko'rsatish",
    articles: (a: number[]) => `${a.join(", ")}-modda`,
    risk: "Xavf",
    priority: "Ustuvorlik",
    views: (n: number) => `${n.toLocaleString("ru-RU")} ko'rish`,
    complaints: (n: number) => `shikoyatlar: ${n}`,
    channel: "Kanal",
    date: "Sana",
    copy: "Nusxa olish",
    copied: "Nusxa olindi",
    showTable: "Jadval ko'rinishida",
    openOriginal: "Asl nusxani ochish",
  },
  status: { violation: "Qoidabuzarlik belgilari", review: "Tekshirish kerak", clean: "Qoidabuzarlik aniqlanmadi" },
  state: { new: "Yangi", confirmed: "Tasdiqlangan", rejected: "Rad etilgan", expert: "Ekspertizada", all: "Barchasi" },
  origin: { monitoring: "Monitoring", complaint: "Shikoyat" },
  layer: { rules: "qoidalar", ml: "ML", llm: "AI-yurist" },
  feed: {
    tabs: { found: "Topilgan", checked: "AI tekshirgan", complaints: "Shikoyatlar", expert: "Ekspertizada", confirmed: "Tasdiqlangan", rejected: "Rad etilgan", all: "Barcha postlar" } as Record<string, string>,
    source: "Manba",
    allSources: "Barcha manbalar",
    search: "Matn bo'yicha qidirish",
    onlyAds: "Faqat reklamaga o'xshashlari",
    prelim: "dastlabki, AI'siz",
    checkAi: "AI-yurist bilan tekshirish",
    checking: "AI-yurist tekshirmoqda… 10–30 soniya, video — 2 daqiqagacha",
    open: "Ishni ochish",
    view: "Ko'rish",
    dupOf: (id: number) => `№${id} ishning nusxasi`,
    contactOf: (id: number) => `№${id} ishdagi kontakt bilan bir xil`,
    copies: (n: number, ch: number) => `Yana ${n} ta nusxa` + (ch > 1 ? ` (${ch} ta kanalda)` : ""),
    empty: "Hozircha bo'sh",
    found: (n: number) => `Topildi: ${n}`,
    ai: (used: number, limit: number) => `Bugungi AI tahlillari: ${used} / ${limit}`,
    limit: "Kunlik AI tahlillari limiti tugadi — rahbarga murojaat qiling",
    kind: { telegram: "Telegram", web: "Sayt", rss: "RSS", complaint: "Shikoyat" } as Record<string, string>,
    hint: "Yig'uvchi manbalarni kechayu kunduz aylanib chiqadi. Postni bepul ko'rish mumkin; AI-yurist uni «AI-yurist bilan tekshirish» tugmasi orqali tekshiradi.",
  },
  post: {
    title: "Lentadagi post",
    notChecked: "AI-yurist bu postni hali tekshirmagan",
    prelim: "Dastlabki baholash (qoidalar + ML, AI'siz)",
    prelimHint: "Bepul avtomatik baholash. Yakuniy belgilar, moddalar va izohni AI-yurist beradi.",
    prelimClean: "Dastlabki baholash qoidabuzarlik belgilarini topmadi",
    dupBanner: (id: number) => `Bu reklama avval ko'rib chiqilgan — №${id} ish`,
    dupHint: "Tekshirilgan reklama matnining nusxasi: qarorni ishda ko'rish mumkin, qayta AI tahlili shart emas.",
    contactBanner: (id: number, v: string) => `Kontakt (${v}) №${id} ishdagi bilan bir xil`,
    copiesTitle: "Bu reklamaning nusxalari",
    contacts: "Reklama beruvchining kontaktlari",
    elsewhere: (n: number) => `yana ${n} ta postda`,
    openCase: "Ishni ochish",
    videoHint: "Video ▶ bosilganda yuklanadi",
    unchecked: "AI bu faylni hali ko'rmagan — nomaqbul kontent ehtimoli uchun yashirilgan",
  },
  card: {
    title: (id: number) => `Ish №${id}`,
    post: "Reklama matni",
    aiVerdict: "AI-yurist xulosasi",
    violations: "Aniqlangan belgilar",
    evidence: "Dalillar",
    layers: "Qatlamlar hissasi",
    model: "Model",
    lawVersion: "Qonun matni versiyasi",
    analyzedAt: "Tahlil qilingan",
    decision: "Inspektor qarori",
    note: "Izoh",
    categories: "Qoidabuzarlik toifalari",
    confirm: "Qoidabuzarlikni tasdiqlash",
    reject: "Rad etish",
    expert: "Ekspertizaga yuborish",
    reopen: "Navbatga qaytarish",
    decidedBy: (who: string, when: string) => `Qaror: ${who}, ${when}`,
    needName: "Sahifa yuqorisida inspektor ismini kiriting",
    warning: "Ogohlantirish loyihasi",
    warningHint: "Tasdiqlangandan keyin mavjud. Loyihani AI tayyorlaydi, inspektor tekshiradi va imzolaydi.",
    generate: "Tayyorlash",
    generating: "Loyiha tayyorlanmoqda, taxminan 30 soniya…",
    contacts: "Reklama beruvchi kontaktlari",
    contactsEmpty: "Matnda kontaktlar yo'q",
    alsoIn: (n: number) => `yana ${n} ta postda`,
    sameText: "Boshqa kanallardagi xuddi shu matn",
    audit: "Harakatlar jurnali",
    notAd: "AI-yurist fikricha, bu reklama emas",
    ownPage:
      "Sotuvchining o'z kanali yoki sahifasiga o'xshaydi (2-modda 9-band). Bu yerda aksiyalar va assortiment haqidagi da'volar reklama hisoblanmaydi. Xorijiy valyutadagi narxlar qoidabuzarlik bo'lib qoladi, xavfli mavzular (dori-darmon, moliya, taqiqlangan tovarlar) esa inspektor tekshiruviga yuboriladi.",
    errors: "Tahlil ogohlantirishlari",
    media: { image: "Biriktirilgan rasm", video: "Biriktirilgan video" },
    mediaText: "Quyidagi matn rasm yoki videodan aniqlangan (izoh bilan birga)",
    openFile: "Faylni ochish",
    sensitive: "Nozik kontent: yalang'ochlik, zo'ravonlik yoki dahshatli sahnalar. Sukut bo'yicha yashirilgan.",
    show: "Ko'rsatish",
    delete: "Ishni o'chirish",
    deleteConfirm: "Ishni qaytarib bo'lmaydigan tarzda o'chirasizmi? Jurnalda faqat o'chirilgani haqida yozuv qoladi.",
    deleteReason: { spam: "Spam yoki trolling", inappropriate: "Nomaqbul kontent", duplicate: "Takror", test: "Test", other: "Boshqa" },
  },
  dash: {
    collected: "Yig'ilgan postlar",
    collectedHint: (n: number) => `${n} ta manba, 24/7 yig'ish`,
    adLike: "Reklamaga o'xshaydi",
    adLikeHint: "bepul saralash: qoidalar + ML",
    reviewed: "AI-yurist tahlil qilgan",
    reviewedHint: "AI inspektor postni ochganda ishga tushadi",
    costHint: (usd: string, n: number) => "≈ $" + usd + ` bir tahlil uchun (${n} ta o'lchov)`,
    decided: "Inspektor qarori",
    decidedHint: (c: number, r: number, e: number) => `tasdiqlangan ${c} · rad etilgan ${r} · ekspertiza ${e}`,
    precisionHint: (p: number) => `tasdiqlanganlar ulushi ${p}%`,
    statusTitle: "Hozirgi holat",
    statusSubtitle: (n: number) => `reklamaga o'xshash ${n} ta post`,
    untouched: "Tegilmagan",
    untouchedHint: "faqat avtomatik baholash",
    waiting: "Qaror kutilmoqda",
    waitingHint: "AI tahlil qildi, inspektor hali qaror qilmadi",
    decidedState: "Qaror qabul qilingan",
    decidedStateHint: "tasdiqlangan, rad etilgan yoki ekspertizada",
    open: "Ochish",
    byCategory: "Toifalar bo'yicha ishlar",
    byDay: "Kunlar bo'yicha topilgan reklama",
    byChannel: "Kanallar",
    casesCol: "Ishlar",
    postsCol: "Postlar",
    adsCol: "Reklamaga o'xshaydi",
    reviewedCol: "AI tahlil qilgan",
    waitingCol: "Qaror kutilmoqda",
    decidedCol: "Hal qilingan",
    dayCol: "Kun",
    categoryCol: "Toifa",
    complaintsRow: "Bot orqali shikoyatlar",
    noData: "Hozircha ma'lumot yo'q — monitoringni ishga tushiring",
  },
  links: {
    title: "Qoidabuzarlar aloqalari",
    subtitle: "Turli kanallar reklamasidagi bitta telefon, bot yoki sayt — ehtimol, bitta reklama beruvchi.",
    kind: { phone: "Telefon", telegram: "Telegram", instagram: "Instagram", domain: "Sayt" },
    contact: "Kontakt",
    channels: "Kanallar",
    posts: "Postlar",
    cases: "Ishlar",
    empty: "Bir nechta kanalda uchraydigan kontaktlar hozircha yo'q",
  },
  sources: {
    title: "Monitoring manbalari",
    hint: "Ochiq Telegram-kanallar, sayt sahifalari va RSS-lentalar. Yig'uvchi ularni jadval bo'yicha, akkauntsiz aylanib chiqadi.",
    kind: { telegram: "Telegram-kanal", web: "Sayt sahifasi", rss: "RSS-lenta" } as Record<string, string>,
    target: "Kanal yoki manzil",
    targetPh: "@channel yoki https://…",
    name: "Nomi",
    interval: "Interval, daq",
    add: "Qo'shish",
    run: "Hozir aylanib chiqish",
    pause: "To'xtatish",
    resume: "Yoqish",
    remove: "O'chirish",
    lastRun: "Oxirgi aylanish",
    status: "Holat",
    posts: "Postlar",
    adLike: "Reklamaga o'xshash",
    never: "hali aylanilmagan",
    paused: "to'xtatilgan",
    confirmDelete: "Manbani o'chirasizmi? Yig'ilgan postlar qoladi.",
    readOnly: "Manbalarni faqat rahbar o'zgartira oladi.",
  },
  users: {
    title: "Foydalanuvchilar",
    username: "Login",
    fullName: "F.I.Sh.",
    role: "Rol",
    password: "Parol (kamida 8 belgi)",
    add: "Qo'shish",
    disabled: "o'chirilgan",
    disable: "O'chirish",
    enable: "Yoqish",
    resetPassword: "Parolni almashtirish",
    newPassword: "Yangi parol (kamida 8 belgi):",
    makeChief: "Rahbar qilish",
    makeInspector: "Inspektor qilish",
    created: "Yaratilgan",
    you: "bu siz",
  },
  audit: {
    case_created: "Ish tizim tomonidan yaratildi",
    case_reanalyzed: "Qayta tahlil",
    complaint_added: "Fuqaro shikoyati qo'shildi",
    decision_confirm: "Qoidabuzarlik tasdiqlandi",
    decision_reject: "Ish rad etildi",
    decision_expert: "Ekspertizaga yuborildi",
    decision_reopen: "Navbatga qaytarildi",
    warning_drafted: "Ogohlantirish loyihasi tayyorlandi",
  },
};

// ---------- узбекская латиница -> кириллица ----------
const KEEP = /\b(AI|ML|Telegram|Instagram|OneID|ms)\b/g; // не транслитерировать (целые слова)
const DIGRAPHS: Record<string, string> = { "o'": "ў", "g'": "ғ", sh: "ш", ch: "ч", yo: "ё", yu: "ю", ya: "я", ye: "е" };
const SINGLE: Record<string, string> = {
  a: "а", b: "б", d: "д", f: "ф", g: "г", h: "ҳ", i: "и", j: "ж", k: "к", l: "л", m: "м", n: "н", o: "о",
  p: "п", q: "қ", r: "р", s: "с", t: "т", u: "у", v: "в", x: "х", y: "й", z: "з", c: "ц", w: "в", "'": "ъ",
};

function cyrChunk(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; ) {
    const two = s.slice(i, i + 2);
    const low2 = two.toLowerCase();
    const c = s[i];
    const prev = i > 0 ? s[i - 1] : "";
    const wordStart = !/[A-Za-z']/.test(prev);
    let rep: string | undefined;
    let len = 1;
    // «yo'q» = y + o' (йўқ), а не yo + ' — апостроф после «o» делает её буквой ў
    const yBeforeOApos = low2 === "yo" && s[i + 2] === "'";
    if (DIGRAPHS[low2] !== undefined && !yBeforeOApos) {
      rep = DIGRAPHS[low2];
      len = 2;
    } else if (c.toLowerCase() === "e") {
      rep = wordStart ? "э" : "е";
    } else if (SINGLE[c.toLowerCase()] !== undefined) {
      rep = SINGLE[c.toLowerCase()];
    }
    if (rep === undefined) {
      out += c;
    } else {
      const upper = c !== c.toLowerCase();
      const allUpper = upper && len === 2 && two[1] !== two[1].toLowerCase();
      out += allUpper ? rep.toUpperCase() : upper ? rep[0].toUpperCase() + rep.slice(1) : rep;
    }
    i += len;
  }
  return out;
}

export function latToCyr(text: string): string {
  const norm = text.replace(/[ʻʼ‘’`´]/g, "'");
  let out = "";
  let last = 0;
  for (const m of norm.matchAll(KEEP)) {
    out += cyrChunk(norm.slice(last, m.index)) + m[0];
    last = (m.index ?? 0) + m[0].length;
  }
  return out + cyrChunk(norm.slice(last));
}

type Deep = string | ((...args: never[]) => string) | { [k: string]: Deep };

function deepCyr<T>(obj: T): T {
  const conv = (v: Deep): Deep => {
    if (typeof v === "string") return latToCyr(v);
    if (typeof v === "function") return ((...a: never[]) => latToCyr(v(...a))) as Deep;
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, conv(x)]));
  };
  return conv(obj as unknown as Deep) as unknown as T;
}

export const STRINGS: Record<Lang, Strings> = { ru, uz, uzc: deepCyr(uz) };
export const LANG_LABEL: Record<Lang, string> = { ru: "RU", uz: "UZ", uzc: "ЎЗ" };

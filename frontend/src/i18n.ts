// Строки интерфейса. Русский и узбекский (латиница) пишутся вручную; узбекская кириллица получается
// транслитерацией из латиницы (latToCyr). Узбекские формулировки нужно проверить носителю языка.

export type Lang = "ru" | "uz" | "uzc";

const ru = {
  brandSubtitle: "Мониторинг рекламы · Закон «О рекламе» ЗРУ-776",
  banner:
    "Прототип для хакатона. Решение о нарушении принимает инспектор — система только находит признаки и доказательства.",
  nav: { queue: "Очередь кейсов", dashboard: "Аналитика", links: "Связи нарушителей", check: "Самопроверка" },
  inspector: { label: "Инспектор", placeholder: "Ваше имя" },
  common: {
    loading: "Загрузка…",
    error: "Не удалось загрузить данные",
    back: "← Назад",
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
  queue: {
    monitorRun: "Проверить новые посты",
    monitorRunning: "Идёт проверка…",
    pending: (n: number) => `Ждут проверки: ${n}`,
    lastRun: (t: number, c: number) => `Последний прогон: проверено ${t}, новых кейсов ${c}`,
    category: "Категория",
    allCategories: "Все категории",
    aiStatus: "Вывод системы",
    any: "Любой",
    origin: "Откуда",
    search: "Поиск по тексту",
    empty: "Кейсов нет",
    found: (n: number) => `Найдено: ${n}`,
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
    hero: "Кейсов найдено",
    posts: "Постов собрано",
    channels: "Каналов",
    notAds: "Не реклама",
    confirmed: "Подтверждено инспектором",
    precision: "Доля подтверждённых",
    precisionHint: (n: number) => `по ${n} решениям инспектора`,
    byCategory: "Кейсы по категориям",
    byDay: "Кейсы по дням публикации",
    byChannel: "Каналы",
    casesCol: "Кейсы",
    postsCol: "Посты",
    confirmedCol: "Подтверждено",
    dayCol: "День",
    categoryCol: "Категория",
    noData: "Данных пока нет — запустите мониторинг",
    rejectedExcluded: "без отклонённых инспектором",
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
  check: {
    title: "Самопроверка рекламы",
    subtitle: "Для бизнеса и блогеров: проверьте текст или макет до публикации.",
    text: "Текст рекламы",
    image: "Изображение (необязательно)",
    quick: "Быстрая проверка",
    deep: "Разбор AI-юристом",
    disclaimer:
      "Результат носит рекомендательный характер, не сохраняется и не передаётся инспекторам. Он не заменяет консультацию юриста.",
    latency: (ms: number) => `${ms} мс`,
    noViolations: "Признаков нарушений не найдено",
    imageNeedsAi: "Изображение читает только AI-юрист",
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
  nav: { queue: "Ishlar navbati", dashboard: "Tahlil", links: "Qoidabuzarlar aloqalari", check: "O'zini tekshirish" },
  inspector: { label: "Inspektor", placeholder: "Ismingiz" },
  common: {
    loading: "Yuklanmoqda…",
    error: "Ma'lumotlarni yuklab bo'lmadi",
    back: "← Orqaga",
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
  queue: {
    monitorRun: "Yangi postlarni tekshirish",
    monitorRunning: "Tekshirilmoqda…",
    pending: (n: number) => `Tekshiruvni kutmoqda: ${n}`,
    lastRun: (t: number, c: number) => `Oxirgi tekshiruv: ${t} ta post, ${c} ta yangi ish`,
    category: "Toifa",
    allCategories: "Barcha toifalar",
    aiStatus: "Tizim xulosasi",
    any: "Istalgan",
    origin: "Manba",
    search: "Matn bo'yicha qidirish",
    empty: "Ishlar yo'q",
    found: (n: number) => `Topildi: ${n}`,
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
    hero: "Topilgan ishlar",
    posts: "Yig'ilgan postlar",
    channels: "Kanallar",
    notAds: "Reklama emas",
    confirmed: "Inspektor tasdiqlagan",
    precision: "Tasdiqlanganlar ulushi",
    precisionHint: (n: number) => `inspektorning ${n} ta qarori bo'yicha`,
    byCategory: "Toifalar bo'yicha ishlar",
    byDay: "E'lon qilingan kunlar bo'yicha ishlar",
    byChannel: "Kanallar",
    casesCol: "Ishlar",
    postsCol: "Postlar",
    confirmedCol: "Tasdiqlangan",
    dayCol: "Kun",
    categoryCol: "Toifa",
    noData: "Hozircha ma'lumot yo'q — monitoringni ishga tushiring",
    rejectedExcluded: "inspektor rad etganlarsiz",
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
  check: {
    title: "Reklamani o'zingiz tekshiring",
    subtitle: "Biznes va blogerlar uchun: matn yoki maketni e'lon qilishdan oldin tekshiring.",
    text: "Reklama matni",
    image: "Rasm (ixtiyoriy)",
    quick: "Tezkor tekshiruv",
    deep: "AI-yurist tahlili",
    disclaimer:
      "Natija tavsiyaviy xususiyatga ega, saqlanmaydi va inspektorlarga berilmaydi. U yurist maslahatining o'rnini bosmaydi.",
    latency: (ms: number) => `${ms} ms`,
    noViolations: "Qoidabuzarlik belgilari topilmadi",
    imageNeedsAi: "Rasmni faqat AI-yurist o'qiydi",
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

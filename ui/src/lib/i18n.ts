import type { Lang } from "./prefs";

export const LANG_LABELS: Record<Lang, string> = {
  en: "English",
  hi: "हिन्दी (Hindi)",
  es: "Español",
};

type Dict = {
  skipToContent: string;
  home: string;
  practice: string;
  results: string;
  lab: string;
  fieldGuide: string;
  status: string;
  privacy: string;
  appMap: string;
  help: string;
  settings: string;
  search: string;
  notifications: string;
  signIn: string;
  getStarted: string;
  openWorkspace: string;
  heroTitleA: string;
  heroTitleB: string;
  heroTitleEm: string;
  heroBody: string;
  tryPractice: string;
  watchWalkthrough: string;
  howItWorks: string;
  yes: string;
  no: string;
  notProvided: string;
  cancel: string;
  saveChanges: string;
  close: string;
  undo: string;
  redo: string;
  exportData: string;
  print: string;
  offlineMsg: string;
  savedMsg: string;
  basicMode: string;
  advancedMode: string;
  readOnlyMode: string;
  quickAdd: string;
  noResultsTitle: string;
  noResultsBody: string;
  clearFilters: string;
  all: string;
  loading: string;
  retry: string;
};

export const I18N: Record<Lang, Dict> = {
  en: {
    skipToContent: "Skip to main content",
    home: "Home",
    practice: "Practice",
    results: "Results",
    lab: "Research lab",
    fieldGuide: "Field guide",
    status: "Status",
    privacy: "Privacy",
    appMap: "App map",
    help: "Help",
    settings: "Settings",
    search: "Search",
    notifications: "Notifications",
    signIn: "Sign in",
    getStarted: "Get started",
    openWorkspace: "Open workspace",
    heroTitleA: "Know when",
    heroTitleB: "to reach out.",
    heroTitleEm: "And when to wait.",
    heroBody:
      "Bring marketing, sales and support into one calm plan. Send every customer a relevant message without crowding their inbox.",
    tryPractice: "Try practice mode (no sign-in)",
    watchWalkthrough: "Start guided tour",
    howItWorks: "How it works",
    yes: "Yes",
    no: "No",
    notProvided: "Not provided",
    cancel: "Cancel",
    saveChanges: "Save changes",
    close: "Close",
    undo: "Undo",
    redo: "Redo",
    exportData: "Export",
    print: "Print",
    offlineMsg: "You appear to be offline. Changes are saved locally in draft and ready to retry when you reconnect.",
    savedMsg: "Changes saved.",
    basicMode: "Basic view",
    advancedMode: "Advanced view",
    readOnlyMode: "Read-only",
    quickAdd: "Quick add",
    noResultsTitle: "No matching records",
    noResultsBody: "Try clearing a filter, checking the spelling, or adding a new record.",
    clearFilters: "Clear all filters",
    all: "All",
    loading: "Loading…",
    retry: "Try again",
  },
  hi: {
    skipToContent: "मुख्य सामग्री पर जाएँ",
    home: "होम",
    practice: "अभ्यास",
    results: "परिणाम",
    lab: "अनुसंधान लैब",
    fieldGuide: "मार्गदर्शिका",
    status: "स्थिति",
    privacy: "गोपनीयता",
    appMap: "ऐप नक्शा",
    help: "मदद",
    settings: "सेटिंग्स",
    search: "खोजें",
    notifications: "सूचनाएँ",
    signIn: "साइन इन करें",
    getStarted: "शुरू करें",
    openWorkspace: "कार्यस्थान खोलें",
    heroTitleA: "जानिए कब",
    heroTitleB: "संपर्क करें।",
    heroTitleEm: "और कब रुकें।",
    heroBody:
      "मार्केटिंग, सेल्स और सपोर्ट को एक शांत योजना में जोड़ें। हर ग्राहक को सही संदेश भेजें बिना इनबॉक्स भरे।",
    tryPractice: "अभ्यास मोड आज़माएँ (बिना साइन-इन)",
    watchWalkthrough: "गाइडेड टूर शुरू करें",
    howItWorks: "यह कैसे काम करता है",
    yes: "हाँ",
    no: "नहीं",
    notProvided: "उपलब्ध नहीं",
    cancel: "रद्द करें",
    saveChanges: "बदलाव सहेजें",
    close: "बंद करें",
    undo: "पूर्ववत करें",
    redo: "फिर से करें",
    exportData: "निर्यात करें",
    print: "प्रिंट करें",
    offlineMsg: "आप ऑफ़लाइन लगते हैं। बदलाव स्थानीय ड्राफ़्ट में सहेजे गए हैं और कनेक्ट होने पर दोबारा भेजने के लिए तैयार हैं।",
    savedMsg: "बदलाव सहेजे गए।",
    basicMode: "सरल दृश्य",
    advancedMode: "उन्नत दृश्य",
    readOnlyMode: "केवल पढ़ने के लिए",
    quickAdd: "जल्दी जोड़ें",
    noResultsTitle: "कोई मेल खाने वाला रिकॉर्ड नहीं मिला",
    noResultsBody: "फ़िल्टर साफ़ करें, वर्तनी जाँचें, या नया रिकॉर्ड जोड़ें।",
    clearFilters: "सभी फ़िल्टर हटाएँ",
    all: "सभी",
    loading: "लोड हो रहा है…",
    retry: "दोबारा कोशिश करें",
  },
  es: {
    skipToContent: "Saltar al contenido principal",
    home: "Inicio",
    practice: "Práctica",
    results: "Resultados",
    lab: "Laboratorio",
    fieldGuide: "Guía",
    status: "Estado",
    privacy: "Privacidad",
    appMap: "Mapa",
    help: "Ayuda",
    settings: "Ajustes",
    search: "Buscar",
    notifications: "Avisos",
    signIn: "Iniciar sesión",
    getStarted: "Comenzar",
    openWorkspace: "Abrir espacio",
    heroTitleA: "Sabe cuándo",
    heroTitleB: "escribir.",
    heroTitleEm: "Y cuándo esperar.",
    heroBody:
      "Reúne marketing, ventas y soporte en un solo plan claro. Envía el mensaje adecuado sin saturar al cliente.",
    tryPractice: "Probar modo práctica (sin registro)",
    watchWalkthrough: "Iniciar recorrido guiado",
    howItWorks: "Cómo funciona",
    yes: "Sí",
    no: "No",
    notProvided: "No proporcionado",
    cancel: "Cancelar",
    saveChanges: "Guardar cambios",
    close: "Cerrar",
    undo: "Deshacer",
    redo: "Rehacer",
    exportData: "Exportar",
    print: "Imprimir",
    offlineMsg: "Parece que estás sin conexión. Los borradores se guardan localmente para reintentar al volver.",
    savedMsg: "Cambios guardados.",
    basicMode: "Vista básica",
    advancedMode: "Vista avanzada",
    readOnlyMode: "Solo lectura",
    quickAdd: "Añadir rápido",
    noResultsTitle: "No hay registros coincidentes",
    noResultsBody: "Prueba a quitar filtros, revisar la ortografía o añadir un registro nuevo.",
    clearFilters: "Limpiar filtros",
    all: "Todo",
    loading: "Cargando…",
    retry: "Reintentar",
  },
};

export function useDict(lang: Lang): Dict {
  return I18N[lang] || I18N.en;
}

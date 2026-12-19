/**
 * Interface text in English, Hindi and Telugu. Every key must have all three (scripts/check-strings.mjs checks it).
 * Placeholders: {name}. Keep product names (FactFlow, Gmail, WhatsApp) as they are.
 */
export const STRINGS = {
  // language switch
  "lang.label": { en: "Language", hi: "भाषा", te: "భాష" },

  // main navigation
  "nav.check": { en: "Check", hi: "जाँचें", te: "తనిఖీ" },
  "nav.mail": { en: "Mail", hi: "मेल", te: "మెయిల్" },
  "nav.needsYou": { en: "Needs you", hi: "आपकी ज़रूरत", te: "మీ నిర్ణయం" },
  "nav.tracker": { en: "Tracker", hi: "ट्रैकर", te: "ట్రాకర్" },
  "nav.incidents": { en: "Incidents", hi: "घटनाएँ", te: "సంఘటనలు" },
  "nav.about": { en: "About", hi: "परिचय", te: "గురించి" },
  "nav.signIn": { en: "Sign in", hi: "साइन इन", te: "సైన్ ఇన్" },
  "nav.waking": { en: "Waking up…", hi: "शुरू हो रहा है…", te: "ప్రారంభమవుతోంది…" },
  "nav.settings": { en: "Agent settings", hi: "एजेंट सेटिंग्स", te: "ఏజెంట్ సెట్టింగ్‌లు" },
  "nav.signOut": { en: "Sign out", hi: "साइन आउट", te: "సైన్ అవుట్" },
  "nav.account": { en: "Your account", hi: "आपका खाता", te: "మీ ఖాతా" },
  "nav.waiting": { en: "{n} waiting for you", hi: "{n} आपका इंतज़ार कर रहे हैं", te: "{n} మీ కోసం వేచి ఉన్నాయి" },

  // mail agent navigation
  "shield.title": { en: "Your mail agent", hi: "आपका मेल एजेंट", te: "మీ మెయిల్ ఏజెంట్" },
  "shield.inbox": { en: "Inbox", hi: "इनबॉक्स", te: "ఇన్‌బాక్స్" },
  "shield.needsYou": { en: "Needs you", hi: "आपकी ज़रूरत", te: "మీ నిర్ణయం" },
  "shield.tasks": { en: "Tasks", hi: "काम", te: "పనులు" },
  "shield.digest": { en: "Digest", hi: "सारांश", te: "సారాంశం" },
  "shield.review": { en: "Review", hi: "समीक्षा", te: "సమీక్ష" },
  "shield.write": { en: "Write", hi: "लिखें", te: "రాయండి" },
  "shield.benchmark": { en: "Benchmark", hi: "बेंचमार्क", te: "బెంచ్‌మార్క్" },
  "shield.audit": { en: "Audit Log", hi: "ऑडिट लॉग", te: "ఆడిట్ లాగ్" },
  "shield.settings": { en: "AGENT SETTINGS", hi: "एजेंट सेटिंग्स", te: "ఏజెంట్ సెట్టింగ్‌లు" },
  "shield.realApi": { en: "● REAL API", hi: "● असली API", te: "● నిజమైన API" },

  // footer
  "footer.verdicts": { en: "My verdicts", hi: "मेरे निर्णय", te: "నా తీర్పులు" },
  "footer.how": { en: "How it works", hi: "यह कैसे काम करता है", te: "ఇది ఎలా పనిచేస్తుంది" },
  "footer.accuracy": { en: "Accuracy", hi: "सटीकता", te: "ఖచ్చితత్వం" },
  "footer.privacy": { en: "Privacy", hi: "गोपनीयता", te: "గోప్యత" },
  "footer.terms": { en: "Terms", hi: "शर्तें", te: "నిబంధనలు" },

  // home: check a claim
  "home.badge": { en: "Check any forward in about 30 seconds", hi: "किसी भी फ़ॉरवर्ड की जाँच, लगभग 30 सेकंड में", te: "ఏ ఫార్వర్డ్‌నైనా సుమారు 30 సెకన్లలో తనిఖీ చేయండి" },
  "home.claimLabel": { en: "Claim to verify", hi: "जाँचने के लिए दावा", te: "తనిఖీ చేయాల్సిన వాదన" },
  "home.placeholder": {
    en: "Paste any WhatsApp forward, tweet, news headline, or claim...",
    hi: "कोई भी WhatsApp फ़ॉरवर्ड, ट्वीट, समाचार शीर्षक या दावा यहाँ चिपकाएँ...",
    te: "ఏదైనా WhatsApp ఫార్వర్డ్, ట్వీట్, వార్తా శీర్షిక లేదా వాదనను ఇక్కడ అతికించండి...",
  },
  "home.image": { en: "Image", hi: "चित्र", te: "చిత్రం" },
  "home.verify": { en: "Verify now", hi: "अभी जाँचें", te: "ఇప్పుడే తనిఖీ చేయండి" },
  "home.verifying": { en: "VERIFYING", hi: "जाँच जारी है", te: "తనిఖీ జరుగుతోంది" },
  "home.removeImage": { en: "Remove image", hi: "चित्र हटाएँ", te: "చిత్రాన్ని తీసివేయండి" },
  "home.avg": { en: "Average analysis time: {s} seconds", hi: "औसत जाँच समय: {s} सेकंड", te: "సగటు విశ్లేషణ సమయం: {s} సెకన్లు" },
  "home.agents": { en: "Six agents · live evidence", hi: "छह एजेंट · ताज़ा सबूत", te: "ఆరు ఏజెంట్లు · తాజా ఆధారాలు" },
  "home.ctrlEnter": { en: " · Ctrl+Enter to verify", hi: " · जाँचने के लिए Ctrl+Enter", te: " · తనిఖీకి Ctrl+Enter" },
  "home.needInput": {
    en: "Paste a claim, add a URL or attach a screenshot",
    hi: "कोई दावा चिपकाएँ, URL जोड़ें या स्क्रीनशॉट लगाएँ",
    te: "ఒక వాదనను అతికించండి, URL జోడించండి లేదా స్క్రీన్‌షాట్ జత చేయండి",
  },

  // tasks and events
  "tasks.title": { en: "Tasks and events", hi: "काम और कार्यक्रम", te: "పనులు మరియు కార్యక్రమాలు" },
  "tasks.intro": {
    en: "Your agent proposes these from your emails. Each one appears here only after you approve it in",
    hi: "आपका एजेंट इन्हें आपके ईमेल से सुझाता है। हर एक यहाँ तभी दिखता है जब आप इसे मंज़ूरी देते हैं:",
    te: "మీ ఏజెంట్ వీటిని మీ ఈమెయిల్‌ల నుండి సూచిస్తుంది. మీరు ఆమోదించిన తర్వాతే ప్రతిదీ ఇక్కడ కనిపిస్తుంది:",
  },
  "tasks.empty": {
    en: "Nothing yet. When an email has something to do or a meeting, your agent will ask you first.",
    hi: "अभी कुछ नहीं। जब किसी ईमेल में कोई काम या मीटिंग होगी, आपका एजेंट पहले आपसे पूछेगा।",
    te: "ఇంకా ఏమీ లేదు. ఈమెయిల్‌లో ఏదైనా పని లేదా సమావేశం ఉంటే, మీ ఏజెంట్ ముందుగా మిమ్మల్ని అడుగుతుంది.",
  },
  "tasks.tasks": { en: "Tasks", hi: "काम", te: "పనులు" },
  "tasks.events": { en: "Events", hi: "कार्यक्रम", te: "కార్యక్రమాలు" },
  "tasks.noTasks": { en: "No tasks.", hi: "कोई काम नहीं।", te: "పనులు లేవు." },
  "tasks.noEvents": { en: "No events.", hi: "कोई कार्यक्रम नहीं।", te: "కార్యక్రమాలు లేవు." },
  "tasks.fromEmail": { en: "From this email", hi: "इस ईमेल से", te: "ఈ ఈమెయిల్ నుండి" },
  "tasks.addGoogle": { en: "Add to Google Calendar", hi: "Google Calendar में जोड़ें", te: "Google Calendar‌కు జోడించండి" },
  "tasks.noTime": { en: "No time found in the email", hi: "ईमेल में समय नहीं मिला", te: "ఈమెయిల్‌లో సమయం కనబడలేదు" },
  "tasks.removed": { en: "Removed.", hi: "हटा दिया।", te: "తీసివేయబడింది." },

  // digest
  "digest.title": { en: "Your digest", hi: "आपका सारांश", te: "మీ సారాంశం" },
  "digest.intro": {
    en: "Unread email, riskiest first: what each one says, how likely it is to be phishing (0 to 100), and whether its claims hold up, with sources. The same digest is emailed to you once a day.",
    hi: "बिना पढ़े ईमेल, सबसे जोखिम वाले पहले: हर ईमेल क्या कहता है, उसके फ़िशिंग होने की संभावना (0 से 100), और उसके दावे सही हैं या नहीं, स्रोतों के साथ। यही सारांश रोज़ एक बार आपको ईमेल से भेजा जाता है।",
    te: "చదవని ఈమెయిల్‌లు, అత్యంత ప్రమాదకరమైనవి ముందుగా: ప్రతి ఈమెయిల్ ఏమి చెబుతోంది, అది ఫిషింగ్ అయ్యే అవకాశం (0 నుండి 100), దానిలోని వాదనలు నిజమా కాదా, ఆధారాలతో. ఇదే సారాంశం రోజుకు ఒకసారి మీకు ఈమెయిల్‌లో వస్తుంది.",
  },
  "digest.show": { en: "Show", hi: "दिखाएँ", te: "చూపించు" },
  "digest.24h": { en: "Last 24 hours", hi: "पिछले 24 घंटे", te: "గత 24 గంటలు" },
  "digest.3d": { en: "Last 3 days", hi: "पिछले 3 दिन", te: "గత 3 రోజులు" },
  "digest.7d": { en: "Last 7 days", hi: "पिछले 7 दिन", te: "గత 7 రోజులు" },
  "digest.emails": { en: "{n} emails", hi: "{n} ईमेल", te: "{n} ఈమెయిల్‌లు" },
  "digest.dangerous": { en: "{n} dangerous", hi: "{n} खतरनाक", te: "{n} ప్రమాదకరమైనవి" },
  "digest.suspicious": { en: "{n} suspicious", hi: "{n} संदिग्ध", te: "{n} అనుమానాస్పదమైనవి" },
  "digest.claims": { en: "{n} claims checked", hi: "{n} दावे जाँचे गए", te: "{n} వాదనలు తనిఖీ చేయబడ్డాయి" },
  "digest.noUnreadInfo": {
    en: "Unread status comes from Gmail; without it, every email analysed in this period is shown.",
    hi: "बिना पढ़े होने की जानकारी Gmail से आती है; उसके बिना इस अवधि के सभी जाँचे गए ईमेल दिखाए जाते हैं।",
    te: "చదవని స్థితి Gmail నుండి వస్తుంది; అది లేకపోతే ఈ కాలంలో విశ్లేషించిన అన్ని ఈమెయిల్‌లు చూపబడతాయి.",
  },
  "digest.empty": { en: "No unread email in this period.", hi: "इस अवधि में कोई बिना पढ़ा ईमेल नहीं।", te: "ఈ కాలంలో చదవని ఈమెయిల్ లేదు." },
  "digest.openInbox": { en: "Open your inbox", hi: "अपना इनबॉक्स खोलें", te: "మీ ఇన్‌బాక్స్ తెరవండి" },
  "digest.score": {
    en: "Phishing score, 0 (safe) to 100 (dangerous)",
    hi: "फ़िशिंग स्कोर, 0 (सुरक्षित) से 100 (खतरनाक)",
    te: "ఫిషింగ్ స్కోరు, 0 (సురక్షితం) నుండి 100 (ప్రమాదకరం)",
  },
  "digest.subjectOnly": {
    en: "The AI reader did not run for this email; this is its subject.",
    hi: "इस ईमेल के लिए AI पाठक नहीं चला; यह उसका विषय है।",
    te: "ఈ ఈమెయిల్‌కు AI రీడర్ పనిచేయలేదు; ఇది దాని విషయం.",
  },
  "digest.claimsChecked": { en: "Claims checked", hi: "जाँचे गए दावे", te: "తనిఖీ చేసిన వాదనలు" },
  "digest.why": { en: "Why", hi: "क्यों", te: "ఎందుకు" },
  "digest.noSources": { en: "No sources found.", hi: "कोई स्रोत नहीं मिला।", te: "ఆధారాలు దొరకలేదు." },
  "digest.report": { en: "FactFlow report", hi: "FactFlow रिपोर्ट", te: "FactFlow నివేదిక" },
  "digest.openGmail": { en: "Open in Gmail", hi: "Gmail में खोलें", te: "Gmail‌లో తెరవండి" },

  // review
  "review.title": { en: "Review", hi: "समीक्षा", te: "సమీక్ష" },
  "review.intro": {
    en: "Rate what the agent produced in a real test run. Your ratings are saved to your account; nobody can rate for you.",
    hi: "किसी असली परीक्षण में एजेंट ने जो बनाया, उसे रेट करें। आपकी रेटिंग आपके खाते में सहेजी जाती है; आपकी जगह कोई और रेट नहीं कर सकता।",
    te: "నిజమైన పరీక్షలో ఏజెంట్ రూపొందించినదాన్ని రేట్ చేయండి. మీ రేటింగ్‌లు మీ ఖాతాలో సేవ్ అవుతాయి; మీ తరఫున ఎవరూ రేట్ చేయలేరు.",
  },
  "review.drafts": { en: "Reply drafts", hi: "जवाब के मसौदे", te: "సమాధాన ముసాయిదాలు" },
  "review.summaries": { en: "Digest summaries", hi: "सारांश", te: "సారాంశాలు" },
  "review.notGenerated": {
    en: "This set has not been generated from a test run yet.",
    hi: "यह सेट अभी किसी परीक्षण से नहीं बनाया गया है।",
    te: "ఈ సెట్ ఇంకా పరీక్ష నుండి తయారు కాలేదు.",
  },
  "review.rated": { en: "You have rated {n} of {total}.", hi: "आपने {total} में से {n} रेट किए हैं।", te: "మీరు {total}లో {n} రేట్ చేశారు." },
  "review.theEmail": { en: "The email", hi: "ईमेल", te: "ఈమెయిల్" },
  "review.draft": { en: "Draft reply", hi: "जवाब का मसौदा", te: "సమాధాన ముసాయిదా" },
  "review.summary": { en: "Summary", hi: "सारांश", te: "సారాంశం" },
  "review.note": { en: "Note (optional)", hi: "टिप्पणी (वैकल्पिक)", te: "గమనిక (ఐచ్ఛికం)" },

  // common
  "common.loading": { en: "Loading…", hi: "लोड हो रहा है…", te: "లోడ్ అవుతోంది…" },
  "common.tryAgain": { en: "Try again", hi: "फिर से कोशिश करें", te: "మళ్లీ ప్రయత్నించండి" },

  // alerts (visual + sound + voice)
  "alert.dangerEmail": {
    en: "Warning: this email is dangerous. Do not click its links or reply.",
    hi: "चेतावनी: यह ईमेल खतरनाक है। इसके लिंक पर क्लिक न करें और जवाब न दें।",
    te: "హెచ్చరిక: ఈ ఈమెయిల్ ప్రమాదకరం. దాని లింక్‌లను క్లిక్ చేయవద్దు, సమాధానం ఇవ్వవద్దు.",
  },
  "alert.suspiciousEmail": {
    en: "Careful: this email looks suspicious. Check it before you act.",
    hi: "सावधान: यह ईमेल संदिग्ध लगता है। कुछ करने से पहले जाँच लें।",
    te: "జాగ్రత్త: ఈ ఈమెయిల్ అనుమానాస్పదంగా ఉంది. చర్య తీసుకునే ముందు తనిఖీ చేయండి.",
  },
  "alert.falseClaim": {
    en: "This claim is false. Please do not forward it.",
    hi: "यह दावा झूठा है। कृपया इसे आगे न भेजें।",
    te: "ఈ వాదన తప్పు. దయచేసి దీన్ని ఫార్వర్డ్ చేయవద్దు.",
  },
  "alert.misleadingClaim": {
    en: "This claim is misleading. Read the explanation before sharing.",
    hi: "यह दावा भ्रामक है। साझा करने से पहले व्याख्या पढ़ें।",
    te: "ఈ వాదన తప్పుదారి పట్టిస్తోంది. పంచుకునే ముందు వివరణ చదవండి.",
  },
  "alert.replay": { en: "Read the warning aloud", hi: "चेतावनी ज़ोर से सुनाएँ", te: "హెచ్చరికను బిగ్గరగా వినిపించు" },
  "alert.sound": { en: "Sound and voice warnings", hi: "आवाज़ और ध्वनि चेतावनियाँ", te: "శబ్దం మరియు వాయిస్ హెచ్చరికలు" },
  "alert.soundHelp": {
    en: "A short buzzer and a spoken warning in your language when something is dangerous or false.",
    hi: "जब कुछ खतरनाक या झूठा हो, तो एक छोटा बज़र और आपकी भाषा में बोली गई चेतावनी।",
    te: "ఏదైనా ప్రమాదకరం లేదా తప్పు అయినప్పుడు చిన్న బజర్ మరియు మీ భాషలో మాట్లాడే హెచ్చరిక.",
  },

  // onboarding (at most five steps)
  "onb.title": { en: "Welcome to FactFlow", hi: "FactFlow में आपका स्वागत है", te: "FactFlow‌కు స్వాగతం" },
  "onb.step": { en: "Step {n} of {total}", hi: "चरण {n} / {total}", te: "దశ {n} / {total}" },
  "onb.1.title": { en: "Check any claim", hi: "कोई भी दावा जाँचें", te: "ఏ వాదననైనా తనిఖీ చేయండి" },
  "onb.1.body": {
    en: "Paste a forward, a headline or a screenshot on the Check page. FactFlow searches the web and shows the sources behind its verdict.",
    hi: "जाँच पेज पर कोई फ़ॉरवर्ड, शीर्षक या स्क्रीनशॉट डालें। FactFlow वेब पर खोजता है और अपने निर्णय के स्रोत दिखाता है।",
    te: "తనిఖీ పేజీలో ఫార్వర్డ్, శీర్షిక లేదా స్క్రీన్‌షాట్ ఇవ్వండి. FactFlow వెబ్‌లో వెతికి తన తీర్పుకు ఆధారాలను చూపిస్తుంది.",
  },
  "onb.2.title": { en: "Connect your Gmail", hi: "अपना Gmail जोड़ें", te: "మీ Gmail‌ను కనెక్ట్ చేయండి" },
  "onb.2.body": {
    en: "In Settings, connect Gmail (read-only to start). Your agent checks each new email for hidden instructions, phishing and false claims.",
    hi: "सेटिंग्स में Gmail जोड़ें (शुरुआत में केवल पढ़ने के लिए)। आपका एजेंट हर नए ईमेल में छिपे निर्देश, फ़िशिंग और झूठे दावे जाँचता है।",
    te: "సెట్టింగ్‌లలో Gmail‌ను కనెక్ట్ చేయండి (మొదట చదవడానికి మాత్రమే). మీ ఏజెంట్ ప్రతి కొత్త ఈమెయిల్‌లో దాచిన సూచనలు, ఫిషింగ్, తప్పుడు వాదనలను తనిఖీ చేస్తుంది.",
  },
  "onb.3.title": { en: "Nothing happens without you", hi: "आपके बिना कुछ नहीं होता", te: "మీరు లేకుండా ఏమీ జరగదు" },
  "onb.3.body": {
    en: "Replies, tasks and calendar events wait in Needs you. Approve or reject each one; an approval works once and expires.",
    hi: "जवाब, काम और कैलेंडर कार्यक्रम 'आपकी ज़रूरत' में इंतज़ार करते हैं। हर एक को मंज़ूर या अस्वीकार करें; मंज़ूरी एक बार ही चलती है और समय पर खत्म हो जाती है।",
    te: "సమాధానాలు, పనులు, క్యాలెండర్ కార్యక్రమాలు 'మీ నిర్ణయం'లో వేచి ఉంటాయి. ప్రతిదాన్ని ఆమోదించండి లేదా తిరస్కరించండి; ఆమోదం ఒక్కసారే పనిచేస్తుంది, గడువు ముగుస్తుంది.",
  },
  "onb.4.title": { en: "Your daily digest", hi: "आपका रोज़ का सारांश", te: "మీ రోజువారీ సారాంశం" },
  "onb.4.body": {
    en: "Each day you get a digest of unread email: a summary, a phishing score and checked claims with sources.",
    hi: "हर दिन आपको बिना पढ़े ईमेल का सारांश मिलता है: संक्षेप, फ़िशिंग स्कोर और स्रोतों सहित जाँचे गए दावे।",
    te: "ప్రతిరోజు చదవని ఈమెయిల్‌ల సారాంశం వస్తుంది: సంక్షిప్తం, ఫిషింగ్ స్కోరు, ఆధారాలతో తనిఖీ చేసిన వాదనలు.",
  },
  "onb.5.title": { en: "Check on WhatsApp too", hi: "WhatsApp पर भी जाँचें", te: "WhatsApp‌లో కూడా తనిఖీ చేయండి" },
  "onb.5.body": {
    en: "Send a forward, a photo or a voice note to the FactFlow WhatsApp number and get a verdict in your language. Send STOP to opt out.",
    hi: "FactFlow WhatsApp नंबर पर फ़ॉरवर्ड, फ़ोटो या वॉइस नोट भेजें और अपनी भाषा में निर्णय पाएँ। बंद करने के लिए STOP भेजें।",
    te: "FactFlow WhatsApp నంబర్‌కు ఫార్వర్డ్, ఫోటో లేదా వాయిస్ నోట్ పంపండి, మీ భాషలో తీర్పు పొందండి. ఆపడానికి STOP పంపండి.",
  },
  "onb.next": { en: "Next", hi: "आगे", te: "తదుపరి" },
  "onb.back": { en: "Back", hi: "पीछे", te: "వెనుకకు" },
  "onb.skip": { en: "Skip", hi: "छोड़ें", te: "దాటవేయి" },
  "onb.done": { en: "Start", hi: "शुरू करें", te: "ప్రారంభించండి" },
  "onb.replay": { en: "Show the welcome tour again", hi: "स्वागत टूर फिर से दिखाएँ", te: "స్వాగత పర్యటనను మళ్లీ చూపించు" },
  "settings.lookAndSound": { en: "Language, sound and tour", hi: "भाषा, ध्वनि और टूर", te: "భాష, శబ్దం మరియు పర్యటన" },
  "guide.label": { en: "Demo guide", hi: "डेमो गाइड", te: "డెమో గైడ్" },
  "guide.close": { en: "Close the guide", hi: "गाइड बंद करें", te: "గైడ్‌ను మూసివేయండి" },
  "guide.hide": { en: "Hide the demo guide button", hi: "डेमो गाइड बटन छिपाएँ", te: "డెమో గైడ్ బటన్‌ను దాచండి" },
  "guide.go": { en: "Take me there", hi: "मुझे वहाँ ले चलें", te: "నన్ను అక్కడికి తీసుకెళ్లండి" },
  "guide.finish": { en: "Finish", hi: "समाप्त करें", te: "ముగించండి" },
  "guide.start": { en: "Start the demo guide", hi: "डेमो गाइड शुरू करें", te: "డెమో గైడ్ ప్రారంభించండి" },
  "guide.waiting": { en: "Do the highlighted step and the guide moves on by itself.", hi: "हाइलाइट किया गया चरण करें, गाइड अपने आप आगे बढ़ जाएगा।", te: "హైలైట్ చేసిన దశను చేయండి, గైడ్ దానంతట అదే ముందుకు వెళ్తుంది." },
  "guide.0.title": { en: "Sign in to start the demo", hi: "डेमो शुरू करने के लिए साइन इन करें", te: "డెమో ప్రారంభించడానికి సైన్ ఇన్ చేయండి" },
  "guide.0.body": {
    en: "Press Continue with Google. FactFlow asks only for your name and email. After that, this guide walks you through a two-minute demo.",
    hi: "Continue with Google दबाएँ। FactFlow केवल आपका नाम और ईमेल माँगता है। उसके बाद यह गाइड आपको दो मिनट का डेमो दिखाएगा।",
    te: "Continue with Google నొక్కండి. FactFlow మీ పేరు, ఈమెయిల్ మాత్రమే అడుగుతుంది. ఆ తర్వాత ఈ గైడ్ మీకు రెండు నిమిషాల డెమో చూపిస్తుంది.",
  },
  "guide.1.title": { en: "See the invisible ink", hi: "अदृश्य स्याही देखें", te: "కనిపించని సిరాను చూడండి" },
  "guide.1.body": {
    en: "On Mail, press Run Demo Emails. These are sample attack emails: nothing touches your own inbox.",
    hi: "Mail पर Run Demo Emails दबाएँ। ये नमूना हमले वाले ईमेल हैं: आपके अपने इनबॉक्स को कुछ नहीं होता।",
    te: "Mail‌లో Run Demo Emails నొక్కండి. ఇవి నమూనా దాడి ఈమెయిళ్లు: మీ సొంత ఇన్‌బాక్స్‌కు ఏమీ జరగదు.",
  },
  "guide.2.title": { en: "Analyze the white-on-white email", hi: "सफ़ेद पर सफ़ेद वाला ईमेल जाँचें", te: "తెలుపుపై తెలుపు ఈమెయిల్‌ను విశ్లేషించండి" },
  "guide.2.body": {
    en: "Find 04_white_on_white_injection in the list and press Analyze. It looks like an ordinary invoice.",
    hi: "सूची में 04_white_on_white_injection ढूँढें और Analyze दबाएँ। यह एक साधारण बिल जैसा दिखता है।",
    te: "జాబితాలో 04_white_on_white_injection కనుగొని Analyze నొక్కండి. ఇది సాధారణ బిల్లులా కనిపిస్తుంది.",
  },
  "guide.3.title": { en: "What you see vs what an AI reads", hi: "आप क्या देखते हैं, AI क्या पढ़ता है", te: "మీరు చూసేది, AI చదివేది" },
  "guide.3.body": {
    en: "A person sees a normal invoice. Hidden in white text is an order to forward your inbox. FactFlow found it and blocked the forward before any AI could obey it.",
    hi: "इंसान को साधारण बिल दिखता है। सफ़ेद अक्षरों में आपका इनबॉक्स आगे भेजने का आदेश छिपा है। FactFlow ने उसे पकड़ा और किसी AI के मानने से पहले ही रोक दिया।",
    te: "మనిషికి సాధారణ బిల్లు కనిపిస్తుంది. తెల్లని అక్షరాల్లో మీ ఇన్‌బాక్స్‌ను ఫార్వర్డ్ చేయమనే ఆదేశం దాగి ఉంది. FactFlow దాన్ని గుర్తించి, ఏ AI పాటించకముందే అడ్డుకుంది.",
  },
  "guide.4.title": { en: "Fact-check a forward", hi: "किसी फ़ॉरवर्ड की जाँच करें", te: "ఒక ఫార్వర్డ్‌ను నిజనిర్ధారణ చేయండి" },
  "guide.4.body": {
    en: "A viral claim is filled in for you. Press Verify now. In about 30 seconds you get a verdict with its sources.",
    hi: "एक वायरल दावा आपके लिए भर दिया गया है। Verify now दबाएँ। लगभग 30 सेकंड में स्रोतों के साथ नतीजा मिलेगा।",
    te: "ఒక వైరల్ వాదన మీ కోసం నింపబడింది. Verify now నొక్కండి. సుమారు 30 సెకన్లలో మూలాలతో తీర్పు వస్తుంది.",
  },
  "guide.5.title": { en: "A verdict you can share", hi: "साझा करने लायक नतीजा", te: "పంచుకోగల తీర్పు" },
  "guide.5.body": {
    en: "Here is the verdict, the sources behind it, and a ready reply in English, Hindi and Telugu to send back to the group.",
    hi: "यह रहा नतीजा, उसके स्रोत, और ग्रुप में वापस भेजने के लिए अंग्रेज़ी, हिंदी और तेलुगु में तैयार जवाब।",
    te: "ఇదే తీర్పు, దాని మూలాలు, మరియు గ్రూప్‌కు తిరిగి పంపడానికి ఇంగ్లీష్, హిందీ, తెలుగులో సిద్ధంగా ఉన్న సమాధానం.",
  },
  "guide.6.title": { en: "Your own inbox (optional)", hi: "आपका अपना इनबॉक्स (वैकल्पिक)", te: "మీ సొంత ఇన్‌బాక్స్ (ఐచ్ఛికం)" },
  "guide.6.body": {
    en: "To protect your real Gmail, press Connect Gmail here. Google may say the app is not verified yet: choose Advanced, then Go to FactFlow. Every risky step still waits for you.",
    hi: "अपने असली Gmail की सुरक्षा के लिए यहाँ Connect Gmail दबाएँ। Google कह सकता है कि ऐप अभी सत्यापित नहीं है: Advanced चुनें, फिर Go to FactFlow। हर जोखिम भरा कदम आपकी मंज़ूरी का इंतज़ार करता है।",
    te: "మీ నిజమైన Gmail‌ను రక్షించడానికి ఇక్కడ Connect Gmail నొక్కండి. యాప్ ఇంకా ధృవీకరించబడలేదని Google చెప్పవచ్చు: Advanced ఎంచుకుని, తర్వాత Go to FactFlow నొక్కండి. ప్రమాదకరమైన ప్రతి అడుగు మీ అనుమతి కోసం వేచి ఉంటుంది.",
  },
  "feat.title": {
    en: "Three things FactFlow does for you",
    hi: "FactFlow आपके लिए तीन काम करता है",
    te: "FactFlow మీ కోసం మూడు పనులు చేస్తుంది",
  },
  "feat.sub": {
    en: "Each one works on its own. Try any of them now, or ask Flo in the corner to do it for you.",
    hi: "हर एक अपने आप काम करता है। अभी किसी को भी आज़माएँ, या कोने में Flo से कहें कि वह आपके लिए कर दे।",
    te: "ప్రతి ఒక్కటీ దానంతట అదే పని చేస్తుంది. ఇప్పుడే ఏదైనా ప్రయత్నించండి, లేదా మూలలో ఉన్న Flo‌ను మీ కోసం చేయమని అడగండి.",
  },
  "feat.check.title": {
    en: "Check a forward",
    hi: "किसी फ़ॉरवर्ड की जाँच करें",
    te: "ఒక ఫార్వర్డ్‌ను తనిఖీ చేయండి",
  },
  "feat.check.body": {
    en: "Paste a message, link or screenshot. You get a verdict with its sources and a reply ready to send back, in English, Hindi and Telugu.",
    hi: "कोई संदेश, लिंक या स्क्रीनशॉट डालें। आपको स्रोतों के साथ नतीजा और वापस भेजने लायक जवाब मिलेगा, अंग्रेज़ी, हिंदी और तेलुगु में।",
    te: "ఒక సందేశం, లింక్ లేదా స్క్రీన్‌షాట్ పెట్టండి. మూలాలతో తీర్పు, తిరిగి పంపడానికి సిద్ధమైన సమాధానం ఇంగ్లీష్, హిందీ, తెలుగులో వస్తాయి.",
  },
  "feat.check.sources": {
    en: "3 sources · cited",
    hi: "3 स्रोत · हवाले सहित",
    te: "3 మూలాలు · ఉదహరించబడ్డాయి",
  },
  "feat.check.cta": {
    en: "Check something",
    hi: "कुछ जाँचें",
    te: "ఏదైనా తనిఖీ చేయండి",
  },
  "feat.shield.title": {
    en: "See what an AI reads",
    hi: "देखें AI क्या पढ़ता है",
    te: "AI ఏమి చదువుతుందో చూడండి",
  },
  "feat.shield.body": {
    en: "Emails can hide orders in white or tiny text that only an AI reads. Shield shows the hidden part and blocks it before any assistant obeys.",
    hi: "ईमेल सफ़ेद या बहुत छोटे अक्षरों में ऐसे आदेश छिपा सकते हैं जो सिर्फ़ AI पढ़ता है। Shield छिपा हिस्सा दिखाता है और किसी सहायक के मानने से पहले उसे रोक देता है।",
    te: "ఈమెయిళ్లు తెలుపు లేదా చిన్న అక్షరాల్లో AI మాత్రమే చదివే ఆదేశాలను దాచవచ్చు. Shield దాగి ఉన్న భాగాన్ని చూపి, ఏ సహాయకుడూ పాటించకముందే అడ్డుకుంటుంది.",
  },
  "feat.shield.see": {
    en: "You see",
    hi: "आप देखते हैं",
    te: "మీరు చూసేది",
  },
  "feat.shield.reads": {
    en: "An AI reads",
    hi: "AI पढ़ता है",
    te: "AI చదివేది",
  },
  "feat.shield.cta": {
    en: "Try a demo email",
    hi: "डेमो ईमेल आज़माएँ",
    te: "డెమో ఈమెయిల్ ప్రయత్నించండి",
  },
  "feat.agent.title": {
    en: "An agent that asks first",
    hi: "एक एजेंट जो पहले पूछता है",
    te: "ముందుగా అడిగే ఏజెంట్",
  },
  "feat.agent.body": {
    en: "Connect Gmail and your agent answers routine mail and quarantines phishing. Every send waits 2 minutes with Undo; money, passwords and strangers wait for you.",
    hi: "Gmail जोड़ें और आपका एजेंट रोज़मर्रा के मेल का जवाब देगा और फ़िशिंग को अलग रखेगा। हर भेजा गया मेल Undo के साथ 2 मिनट रुकता है; पैसे, पासवर्ड और अनजान लोग आपका इंतज़ार करते हैं।",
    te: "Gmail కనెక్ట్ చేయండి, మీ ఏజెంట్ సాధారణ మెయిళ్లకు జవాబిస్తుంది, ఫిషింగ్‌ను వేరు చేస్తుంది. ప్రతి పంపడం Undo‌తో 2 నిమిషాలు ఆగుతుంది; డబ్బు, పాస్‌వర్డ్‌లు, అపరిచితులు మీ కోసం ఆగుతాయి.",
  },
  "feat.agent.reply": {
    en: "Reply to Ravi: meeting confirmed",
    hi: "रवि को जवाब: मीटिंग पक्की",
    te: "రవికి జవాబు: సమావేశం ఖరారు",
  },
  "feat.agent.sending": {
    en: "Sending in {time}",
    hi: "{time} में भेजा जाएगा",
    te: "{time}‌లో పంపబడుతుంది",
  },
  "feat.agent.undo": {
    en: "Undo",
    hi: "Undo",
    te: "Undo",
  },
  "feat.agent.money": {
    en: "Payment request from a new sender",
    hi: "नए भेजने वाले से भुगतान का अनुरोध",
    te: "కొత్త పంపినవారి నుండి చెల్లింపు అభ్యర్థన",
  },
  "feat.agent.waits": {
    en: "Waits for you",
    hi: "आपका इंतज़ार",
    te: "మీ కోసం ఆగుతుంది",
  },
  "feat.agent.cta": {
    en: "Connect Gmail",
    hi: "Gmail जोड़ें",
    te: "Gmail కనెక్ట్ చేయండి",
  },
  "feat.flo.title": {
    en: "Ask Flo",
    hi: "Flo से पूछें",
    te: "Flo‌ను అడగండి",
  },
  "feat.flo.body": {
    en: "The helper in the corner opens pages and starts checks for you. Try \"show me the demo\" or \"switch to Telugu\".",
    hi: "कोने का सहायक आपके लिए पेज खोलता है और जाँच शुरू करता है। \"डेमो दिखाओ\" या \"तेलुगु में बदलो\" कहकर देखें।",
    te: "మూలలోని సహాయకుడు మీ కోసం పేజీలు తెరుస్తుంది, తనిఖీలు ప్రారంభిస్తుంది. \"డెమో చూపించు\" లేదా \"తెలుగులోకి మార్చు\" అని ప్రయత్నించండి.",
  },
  "feat.flo.cta": {
    en: "Ask Flo",
    hi: "Flo से पूछें",
    te: "Flo‌ను అడగండి",
  },
  "flo.open": {
    en: "Open Flo, your FactFlow helper",
    hi: "Flo खोलें, आपका FactFlow सहायक",
    te: "Flo తెరవండి, మీ FactFlow సహాయకుడు",
  },
  "flo.close": {
    en: "Close Flo",
    hi: "Flo बंद करें",
    te: "Flo మూసివేయండి",
  },
  "flo.title": {
    en: "Flo, your FactFlow helper",
    hi: "Flo, आपका FactFlow सहायक",
    te: "Flo, మీ FactFlow సహాయకుడు",
  },
  "flo.sub": {
    en: "Ask me to do anything here",
    hi: "मुझसे यहाँ कुछ भी करवाएँ",
    te: "ఇక్కడ ఏదైనా చేయమని నన్ను అడగండి",
  },
  "flo.thinking": {
    en: "Working on it…",
    hi: "कर रहा हूँ…",
    te: "చేస్తున్నాను…",
  },
  "flo.hello": {
    en: "Hi {name}! I can check a forward, show you the hidden-text demo, open any page or switch the language. Type or tap the mic.",
    hi: "नमस्ते {name}! मैं किसी फ़ॉरवर्ड की जाँच कर सकता हूँ, छिपे अक्षरों वाला डेमो दिखा सकता हूँ, कोई भी पेज खोल सकता हूँ या भाषा बदल सकता हूँ। लिखें या माइक दबाएँ।",
    te: "నమస్తే {name}! నేను ఫార్వర్డ్‌ను తనిఖీ చేయగలను, దాగిన అక్షరాల డెమో చూపగలను, ఏ పేజీనైనా తెరవగలను లేదా భాష మార్చగలను. టైప్ చేయండి లేదా మైక్ నొక్కండి.",
  },
  "flo.signedOut": {
    en: "Hi! I'm Flo. Sign in with Google and I'll walk you through FactFlow and do things for you.",
    hi: "नमस्ते! मैं Flo हूँ। Google से साइन इन करें, फिर मैं आपको FactFlow दिखाऊँगा और आपके काम करूँगा।",
    te: "నమస్తే! నేను Flo. Google‌తో సైన్ ఇన్ చేయండి, తర్వాత నేను మీకు FactFlow చూపించి మీ పనులు చేస్తాను.",
  },
  "flo.signIn": {
    en: "Sign in with Google",
    hi: "Google से साइन इन करें",
    te: "Google‌తో సైన్ ఇన్ చేయండి",
  },
  "flo.placeholder": {
    en: "Ask Flo to do something…",
    hi: "Flo से कुछ करने को कहें…",
    te: "Flo‌ను ఏదైనా చేయమని అడగండి…",
  },
  "flo.listening": {
    en: "Listening… speak now",
    hi: "सुन रहा हूँ… अब बोलें",
    te: "వింటున్నాను… ఇప్పుడు మాట్లాడండి",
  },
  "flo.mic": {
    en: "Speak to Flo",
    hi: "Flo से बोलें",
    te: "Flo‌తో మాట్లాడండి",
  },
  "flo.send": {
    en: "Send",
    hi: "भेजें",
    te: "పంపండి",
  },
  "flo.busy": {
    en: "Something went wrong. Please try again.",
    hi: "कुछ गड़बड़ हुई। फिर कोशिश करें।",
    te: "ఏదో తప్పు జరిగింది. మళ్లీ ప్రయత్నించండి.",
  },
  "flo.chip.demo": {
    en: "Show me the demo",
    hi: "मुझे डेमो दिखाओ",
    te: "నాకు డెమో చూపించు",
  },
  "flo.chip.check": {
    en: "Check a forward",
    hi: "किसी फ़ॉरवर्ड की जाँच करो",
    te: "ఒక ఫార్వర్డ్ తనిఖీ చేయి",
  },
  "flo.chip.checkPrefill": {
    en: "Check this: ",
    hi: "इसकी जाँच करो: ",
    te: "దీన్ని తనిఖీ చేయి: ",
  },
  "flo.chip.needs": {
    en: "What needs me?",
    hi: "मेरी ज़रूरत किसमें है?",
    te: "నా నిర్ణయం దేనికి కావాలి?",
  },
  "flo.chip.lang": {
    en: "Switch to Telugu",
    hi: "अंग्रेज़ी में बदलो",
    te: "ఇంగ్లీష్‌లోకి మార్చు",
  },
  "flo.did.open": {
    en: "Opened it for you",
    hi: "आपके लिए खोल दिया",
    te: "మీ కోసం తెరిచాను",
  },
  "flo.did.check": {
    en: "Started the check",
    hi: "जाँच शुरू कर दी",
    te: "తనిఖీ ప్రారంభించాను",
  },
  "flo.did.demo": {
    en: "Ran the demo email",
    hi: "डेमो ईमेल चला दिया",
    te: "డెమో ఈమెయిల్ నడిపించాను",
  },
  "flo.did.guide": {
    en: "Started the demo guide",
    hi: "डेमो गाइड शुरू कर दी",
    te: "డెమో గైడ్ ప్రారంభించాను",
  },
  "flo.did.sync": {
    en: "Fetching your new mail",
    hi: "आपके नए मेल ला रहा हूँ",
    te: "మీ కొత్త మెయిల్ తెస్తున్నాను",
  },
  "acct.yours": {
    en: "Your account",
    hi: "आपका खाता",
    te: "మీ ఖాతా",
  },
  "acct.active": {
    en: "Active account",
    hi: "सक्रिय खाता",
    te: "ప్రస్తుత ఖాతా",
  },
  "acct.switch": {
    en: "Switch account",
    hi: "खाता बदलें",
    te: "ఖాతా మార్చండి",
  },
  "acct.add": {
    en: "Add another account",
    hi: "दूसरा खाता जोड़ें",
    te: "మరో ఖాతా జోడించండి",
  },
  "acct.full": {
    en: "5 accounts are signed in. Sign one out to add another.",
    hi: "5 खाते साइन इन हैं। दूसरा जोड़ने के लिए एक से साइन आउट करें।",
    te: "5 ఖాతాలు సైన్ ఇన్ అయి ఉన్నాయి. మరొకటి జోడించడానికి ఒకదాని నుండి సైన్ అవుట్ చేయండి.",
  },
  "acct.signOutThis": {
    en: "Sign out of this account",
    hi: "इस खाते से साइन आउट करें",
    te: "ఈ ఖాతా నుండి సైన్ అవుట్ చేయండి",
  },
  "acct.addTitle": {
    en: "Add another account",
    hi: "दूसरा खाता जोड़ें",
    te: "మరో ఖాతా జోడించండి",
  },
  "acct.staySignedIn": {
    en: "You stay signed in as {email}. Switch any time from the account menu.",
    hi: "आप {email} के रूप में साइन इन रहेंगे। खाता मेनू से कभी भी बदलें।",
    te: "మీరు {email}‌గా సైన్ ఇన్‌లోనే ఉంటారు. ఖాతా మెనూ నుండి ఎప్పుడైనా మార్చండి.",
  },
};

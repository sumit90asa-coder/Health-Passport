"""English, Hindi, and Marathi prompts & language-selection helpers for phone calls."""

from __future__ import annotations

import re
from typing import Final

# DTMF menu: 1 = Hindi, 2 = Marathi, 3 = English
DTMF_LANGUAGE_MAP: Final[dict[str, str]] = {
    "1": "hi",
    "2": "mr",
    "3": "en",
}

SARVAM_LANG_CODE: Final[dict[str, str]] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "mr": "mr-IN",
}

_LANG_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("mr", re.compile(r"\b(marathi|mr)\b|मराठी|मराठीत|मराठीमध्ये", re.I)),
    ("hi", re.compile(r"\b(hindi|hi|hinglish)\b|हिंदी|हिन्दी|हिंदी में", re.I)),
    ("en", re.compile(r"\b(english|en|inglish)\b|इंग्लिश|अंग्रेजी|इंग्रजी", re.I)),
)

_YES_RE = re.compile(
    r"\b(yes|yeah|yep|correct|right|haan|ha|ji|bilkul|sahi|ho|hoy|barobar|1)\b|हाँ|हां|जी|सही|हो|होय|बरोबर",
    re.I,
)
_NO_RE = re.compile(
    r"\b(no|nope|wrong|incorrect|nahi|nahin|galat|na|chuk|2)\b|नहीं|गलत|नाही|चूक",
    re.I,
)
_REPEAT_RE = re.compile(
    r"\b(repeat|again|pardon|slow|slower|dobara|phir\s+se|punha|parat)\b|दोबारा|फिर से|पुन्हा|परत|हळू",
    re.I,
)
_END_RE = re.compile(
    r"\b(bye|goodbye|thank\s*you|thanks|end\s*call|hang\s*up|dhanyavad|shukriya|dhanyawaad)\b|"
    r"धन्यवाद|शुक्रिया|आभार|बाय|कॉल बंद",
    re.I,
)
_EMERGENCY_RE = re.compile(
    r"\b(chest\s*pain|cannot\s*breathe|can't\s*breathe|heart\s*attack|stroke|unconscious|"
    r"severe\s*bleeding|emergency|suicid)\b|"
    r"सीने में दर्द|सांस नहीं|हार्ट अटैक|बेहोश|छातीत दुख|श्वास घेता येत नाही|इमरजेंसी",
    re.I,
)

PROMPTS: Final[dict[str, dict[str, str]]] = {
    "en": {
        "welcome": (
            "Welcome to Health Passport. Which language would you prefer? "
            "Press 1 or say Hindi. Press 2 or say Marathi. Press 3 or say English."
        ),
        "ask_id": "Please enter your 6-digit Patient ID on your keypad, or say the numbers slowly.",
        "confirm_id": "You entered Patient ID {code}. Is that correct? Press 1 for yes, or press 2 for no.",
        "invalid_id": "I could not find that Patient ID. Please say or enter your Patient ID again.",
        "max_retries": "I could not verify a Patient ID after several tries. Please check your ID and call again. Goodbye.",
        "ready": (
            "Thank you. I am ready to help you understand your medical records. "
            "Would you like to hear your prescription, when to take your medicines, "
            "your lab report, or your next doctor visit?"
        ),
        "missing": "I could not find this information in your available medical records.",
        "silence": "I did not hear anything. Please tell me how I can help you, or say goodbye to end the call.",
        "source_prescription": "This information is mentioned in your prescription.",
        "source_lab_report": "This information is mentioned in your lab report.",
        "source_discharge_summary": "This information is mentioned in your discharge summary.",
        "source_generic": "This information is mentioned in your medical record.",
        "emergency": (
            "This sounds like an emergency. Please call emergency services at 108 or 112 "
            "or go to the nearest hospital right away. I cannot diagnose emergencies."
        ),
        "goodbye": "Thank you for calling Health Passport. Take care. Goodbye.",
    },
    "hi": {
        "welcome": (
            "हेल्थ पासपोर्ट में आपका स्वागत है। आप कौन सी भाषा चुनना चाहेंगे? "
            "हिंदी के लिए 1 दबाएँ या हिंदी बोलें। मराठी के लिए 2 दबाएँ या मराठी बोलें। इंग्लिश के लिए 3 दबाएँ या इंग्लिश बोलें।"
        ),
        "ask_id": "कृपया अपना 6 अंकों का पेशेंट आईडी कीपैड पर दबाएँ या धीरे से बोलें।",
        "confirm_id": "आपने पेशेंट आईडी {code} दर्ज किया है। क्या यह सही है? हाँ के लिए 1 दबाएँ या ना के लिए 2 दबाएँ।",
        "invalid_id": "यह पेशेंट आईडी नहीं मिला। कृपया अपना पेशेंट आईडी दोबारा बोलें या दर्ज करें।",
        "max_retries": "कई प्रयासों के बाद भी पेशेंट आईडी सत्यापित नहीं हो सका। कृपया जाँच कर दोबारा कॉल करें। धन्यवाद।",
        "ready": (
            "धन्यवाद। मैं आपके मेडिकल रिकॉर्ड समझने में मदद कर सकती हूँ। "
            "क्या आप अपना पर्चा, दवा लेने का समय, रिपोर्ट, या अगली डॉक्टर विजिट के बारे में जानना चाहते हैं?"
        ),
        "missing": "मुझे आपके उपलब्ध मेडिकल रिकॉर्ड में यह जानकारी नहीं मिली।",
        "silence": "मुझे कुछ सुनाई नहीं दिया। कृपया बताएँ मैं कैसे मदद करूँ, या कॉल समाप्त करने के लिए धन्यवाद कहें।",
        "source_prescription": "यह जानकारी आपके पर्चे में दर्ज है।",
        "source_lab_report": "यह जानकारी आपकी लैब रिपोर्ट में दर्ज है।",
        "source_discharge_summary": "यह जानकारी आपकी डिस्चार्ज समरी में दर्ज है।",
        "source_generic": "यह जानकारी आपके मेडिकल रिकॉर्ड में दर्ज है।",
        "emergency": (
            "यह आपात स्थिति लग रही है। कृपया तुरंत 108 या 112 पर कॉल करें या नजदीकी अस्पताल जाएँ।"
        ),
        "goodbye": "हेल्थ पासपोर्ट पर कॉल करने के लिए धन्यवाद। अपना ध्यान रखें।",
    },
    "mr": {
        "welcome": (
            "हेल्थ पासपोर्टमध्ये तुमचे स्वागत आहे. तुम्हाला कोणती भाषा हवी आहे? "
            "हिंदीसाठी 1 दाबा किंवा हिंदी बोला. मराठीसाठी 2 दाबा किंवा मराठी बोला. इंग्लिशसाठी 3 दाबा किंवा इंग्लिश बोला."
        ),
        "ask_id": "कृपया तुमचा 6 अंकी पेशंट आयडी कीपॅडवर दाबा किंवा हळू सांगा.",
        "confirm_id": "तुम्ही {code} हा पेशंट आयडी टाकला आहे. बरोबर आहे का? हो साठी 1 दाबा किंवा नाही साठी 2 दाबा.",
        "invalid_id": "हा पेशंट आयडी सापडला नाही. कृपया तुमचा पेशंट आयडी पुन्हा सांगा किंवा टाइप करा.",
        "max_retries": "अनेक प्रयत्नांनंतरही पेशंट आयडी तपासता आला नाही. कृपया तपासून पुन्हा कॉल करा. धन्यवाद.",
        "ready": (
            "धन्यवाद. मी तुम्हाला तुमच्या वैद्यकीय नोंदी समजून घेण्यासाठी मदत करू शकते. "
            "तुम्हाला औषधांची माहिती, औषध घेण्याची वेळ, रिपोर्ट, की पुढची डॉक्टरांची भेट जाणून घ्यायची आहे?"
        ),
        "missing": "मला तुमच्या उपलब्ध वैद्यकीय नोंदींमध्ये ही माहिती सापडली नाही.",
        "silence": "मला काही ऐकू आले नाही. कृपया मला सांगा मी कशी मदत करू, किंवा कॉल बंद करण्यासाठी धन्यवाद म्हणा.",
        "source_prescription": "ही माहिती तुमच्या प्रिस्क्रिप्शनमध्ये लिहिली आहे.",
        "source_lab_report": "ही माहिती तुमच्या लॅब रिपोर्टमध्ये लिहिली आहे.",
        "source_discharge_summary": "ही माहिती तुमच्या डिस्चार्ज समरीमध्ये लिहिली आहे.",
        "source_generic": "ही माहिती तुमच्या वैद्यकीय नोंदीत लिहिली आहे.",
        "emergency": (
            "ही आणीबाणीची स्थिती वाटते. कृपया लगेच 108 किंवा 112 वर कॉल करा किंवा जवळच्या रुग्णालयात जा."
        ),
        "goodbye": "धन्यवाद. काळजी घ्या.",
    },
}


def prompt(lang: str, key: str, **kwargs: object) -> str:
    table = PROMPTS.get(lang, PROMPTS["en"])
    template = table.get(key, PROMPTS["en"][key])
    return template.format(**kwargs) if kwargs else template


def detect_language_choice(text: str, dtmf: str | None = None) -> str | None:
    if dtmf and dtmf.strip() in DTMF_LANGUAGE_MAP:
        return DTMF_LANGUAGE_MAP[dtmf.strip()]
    for code, pat in _LANG_PATTERNS:
        if pat.search(text or ""):
            return code
    return None


def is_yes(text: str, dtmf: str | None = None) -> bool:
    if dtmf == "1":
        return True
    return bool(_YES_RE.search(text or ""))


def is_no(text: str, dtmf: str | None = None) -> bool:
    if dtmf == "2":
        return True
    return bool(_NO_RE.search(text or ""))


def is_repeat_request(text: str) -> bool:
    return bool(_REPEAT_RE.search(text or ""))


def is_end_call(text: str) -> bool:
    return bool(_END_RE.search(text or ""))


def is_emergency(text: str) -> bool:
    return bool(_EMERGENCY_RE.search(text or ""))

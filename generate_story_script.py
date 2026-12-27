#!/usr/bin/env python3
"""
2-Part Vikram-Betal Hindi Story Generator & Strict JSON Validator (Story-1 Grade Katha Pacing).

Generates an unhurried, clear, dialogue-rich 2-part bundle inside `01_Scripts/Story_XX/`:
  - `part_01_script.json`: 14-17 lines (~230-285 words, ~95-120s):
      Hook -> Night Walk -> Backstory -> Clear Rule -> Character Scenes -> Climax -> 3-Option Riddle + Threat + Comment CTA
  - `part_02_script.json`: 9-10 lines (~170-205 words, ~65-85s):
      Riddle Recap + 3 Options -> Step-by-Step Full-Stage Verdict -> Moral -> Betal Escapes -> Next Story Teaser + Follow CTA
  - `story_meta.json`: 1-to-1 `*highlighted*` Hinglish captions, numbered options, and YouTube packaging metadata
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SCRIPTS_DIR = HERE / "01_Scripts"
EXPORTS_DIR = HERE / "07_Export"
USED_REGISTRY = SCRIPTS_DIR / "used_stories.json"

VALID_CHARACTERS = ("NARRATOR", "VIKRAM", "BETAL")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
BRACKET_CUE_RE = re.compile(r"\[[a-zA-Z0-9_\s]+\]")


def _load_env_key(name: str) -> str:
    for env_path in (HERE / ".env", HERE.parent / ".env"):
        if env_path.exists():
            for raw in env_path.read_text(encoding="utf-8-sig").splitlines():
                line = raw.strip()
                if line.startswith(f"{name}="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    if os.environ.get(name):
        return os.environ[name].strip()
    return ""


STORY_BANK: list[dict[str, Any]] = [
    {
        "story_key": "teen_sapnon_ka_matka",
        "title": "Teen Sapnon Ka Matka",
        "hindi_title": "तीन सपनों का मटका",
        "yt_title_part1": "Ek Shraapit Matka: Kiski Jaan Gayi? #shorts",
        "yt_title_part2": "Vikram Ka Faisla: Matke Ka Asli Doshi! #shorts",
        "thumb_text_part1": "EK JAAN KI SHART",
        "thumb_text_part2": "ASLI DOSHI KAUN",
        "moral": "लोभ सिर्फ़ धन चुराता है, पर अंधी ताक़त पूरे समाज का न्याय कुचल देती है।",
        "scene_theme": "matka_full",
        "options": ["1. SOM — SONA CHHUPAYA", "2. MANGAL — ZULM KIYA", "3. BUDH — MUHAR TODI"],
        "next_teaser_hi": "अगली कहानी — चिता से ज़िंदा लौटी एक राजकुमारी और उसके तीन प्रेमी! अभी फ़ॉलो करें!",
        "next_teaser_hinglish": "Agli kahani — chita se zinda lauti ek Rajkumari aur 3 premi! Follow karo!",
        "captions_part1_hinglish": [
            "Kya ek *jaadui matka* aapke *3 sapne* poore kar sakta hai... agar *aadhi raat ek ki jaan* jaani tay ho?",
            "Amavasya ki *kaali raat...* Raja *Vikram* ne phir *Betal* ko kandhe par laada.",
            "Sun *Vikram...* aaj ek aisi kahani, jismein *sapnon ki qimat* ek *jaan* ban gayi!",
            "Kisi gaanv mein *teen gareeb dost* rehte the — *Som, Mangal aur Budh.*",
            "Akaal mein kaam khojte teeno *tez aandhi* mein phans gaye... aur ek *purane mandir* ja pahunche.",
            "Wahan andhere mein unhein ek *chamakta matka* mila... jis par *3 sunehri muhrein* thin.",
            "Matke par likha tha — *3 sapne maango,* par *aadhi raat* ek ko *saza mein jaan* deni hogi!",
            "Pahle *Som* aage badha — *meri gareebi mita do!* Muhar todi... aur *sone ke sikke* baras pade.",
            "Par *laalchi Som* ne chupchap aadha sona *thhaile mein chhupa liya...* aur doston se chhal kiya.",
            "Ab *Mangal* ki baari thi — usne doosri muhar todi, *mujhe ilaaqe ka senapati bana do!*",
            "*Taqat* milte hi *Mangal* badal gaya... woh *nirdosh gaanv walon* par *zulm* dhaane laga.",
            "Aakhir mein *Budh* aaya — uski *boodhi maa* maranasann thi. Rote hue teesri muhar todi —",
            "*Mujhe daulat nahi,* bas meri *marti maa ki saansein* lauta do! Aur uski maa theek ho gayi.",
            "Theek *aadhi raat* mandir kaanpa — *3 sapne poore hue,* ab *ek ki bali* hogi!",
            "Bol *Vikram!* Maut ki saza kise mile? *1. Som...* *2. Mangal...* ya *3. Budh?*",
            "Yaad rakh... jawab jaante hue *chup raha,* to tere *sir ke hazaar tukde!*",
            "Asli doshi kaun — *Pahla, Doosra ya Teesra?* *Comment karo...* kal milega *Vikram ka faisla!*",
        ],
        "captions_part2_hinglish": [
            "Bol *Vikram...* us *shraapit matke* ki *maut wali saza* aakhir kise milni chahiye?",
            "*1. Som* jisne sona chhupaya... *2. Mangal* jisne zulm kiya... ya *3. Budh* jisne maa bachayi?",
            "Raja *Vikram* ne *shant aur gambhir* swar mein kaha —",
            "Sun *Betal...* *Budh* ne niswarth prem se *maa ke praan* bachaye — kisi ko bachana paap nahi, woh *nirdosh* hai.",
            "Doosre number par *Som* — usne lalach mein *sona chhupaya,* par kisi nirdosh ka *khoon nahi baha.*",
            "Lekin *Mangal* ne taqat milte hi ahankar mein *begunahon par zulm* kiya aur *nyay* kuchla!",
            "*Lobh* sirf dhan churata hai, par *andhi taqat nyay mitati hai* — asli haqdar *Mangal* hi hai!",
            "*Wah Vikram!* Bilkul *sahi jawab!* Par tu phir *bol pada raja...* ab *main chala!*",
            "Aur *Betal* udkar phir usi *peepal ke ped* par ja latka... *Vikram* muskurate hue laut pade.",
            "*Agli kahani...* chita se zinda lauti *Rajkumari* aur *3 premi* — asli pati kaun? *Follow karo!*",
        ],
        "part_01": [
            {"character": "NARRATOR", "text": "क्या एक जादुई मटका आपके तीन सपने पूरे कर सकता है... अगर आधी रात किसी एक की जान जानी तय हो?"},
            {"character": "NARRATOR", "text": "अमावस्या की काली रात... राजा विक्रम ने फिर बेताल को कंधे पर लादा।"},
            {"character": "BETAL", "text": "सुन विक्रम... आज एक ऐसी कहानी, जिसमें तीन दोस्तों के सपनों की क़ीमत... एक जान बन गई!"},
            {"character": "NARRATOR", "text": "किसी गाँव में तीन गरीब दोस्त रहते थे — सोम, मंगल और बुध।"},
            {"character": "NARRATOR", "text": "अकाल में काम खोजते हुए तीनों तेज़ आँधी में फँस गए... और एक पुराने मंदिर जा पहुँचे।"},
            {"character": "NARRATOR", "text": "वहाँ अँधेरे में उन्हें एक चमकता मटका मिला... जिस पर तीन सुनहरी मुहरें जड़ी थीं।"},
            {"character": "NARRATOR", "text": "मटके पर लिखा था — तीन मुहरें तोड़कर तीन सपने माँगो... पर आधी रात एक को सज़ा में जान देनी होगी!"},
            {"character": "NARRATOR", "text": "पहले सोम आगे बढ़ा — मेरी गरीबी मिटा दो! उसने पहली मुहर तोड़ी... और सोने के सिक्के बरस पड़े।"},
            {"character": "NARRATOR", "text": "पर लालची सोम ने चुपचाप आधा सोना थैले में छुपा लिया... और दोस्तों से छल किया।"},
            {"character": "NARRATOR", "text": "अब मंगल की बारी थी। उसने दूसरी मुहर तोड़कर कहा — मुझे पूरे इलाके का सेनापति बना दो!"},
            {"character": "NARRATOR", "text": "ताक़त मिलते ही मंगल बदल गया... वह निर्दोष गाँव वालों पर ज़ुल्म ढाने लगा।"},
            {"character": "NARRATOR", "text": "आखिर में बुध आया — उसकी बूढ़ी माँ मरणासन्न थी। उसने रोते हुए तीसरी मुहर तोड़ी —"},
            {"character": "NARRATOR", "text": "मुझे दौलत नहीं, बस मेरी मरती माँ की साँसें लौटा दो! और उसकी माँ ठीक हो गई।"},
            {"character": "NARRATOR", "text": "ठीक आधी रात मंदिर काँप उठा... मटके से आवाज़ गूँजी — तीन सपने पूरे हुए, अब एक की बलि होगी!"},
            {"character": "BETAL", "text": "बोल विक्रम! मौत की सज़ा किसे मिले? पहला सोम... दूसरा मंगल... या तीसरा बुध?"},
            {"character": "BETAL", "text": "याद रख... जवाब जानते हुए चुप रहा, तो तेरे सिर के हज़ार टुकड़े!"},
            {"character": "NARRATOR", "text": "असली दोषी कौन है — पहला, दूसरा या तीसरा? कमेंट करो... कल मिलेगा विक्रम का फैसला!"},
        ],
        "part_02": [
            {"character": "BETAL", "text": "बोल विक्रम... उस श्रापित मटके की मौत वाली सज़ा आखिर किसे मिलनी चाहिए?"},
            {"character": "BETAL", "text": "पहला सोम जिसने सोना छुपाया... दूसरा मंगल जिसने ज़ुल्म किया... या तीसरा बुध जिसने माँ की जान बचाई?"},
            {"character": "NARRATOR", "text": "राजा विक्रम ने शांत और गंभीर स्वर में कहा —"},
            {"character": "VIKRAM", "text": "सुन बेताल... सबसे पहले बुध की बात करें — उसने निस्वार्थ प्रेम से अपनी मरती हुई माँ के प्राण बचाए। किसी की जान बचाना कभी पाप नहीं होता, इसलिए बुध बिल्कुल निर्दोष है।"},
            {"character": "VIKRAM", "text": "दूसरे नंबर पर सोम — उसने लालच में सोना ज़रूर छुपाया और मित्रता से छल किया... पर उसके लोभ से किसी निर्दोष का ख़ून नहीं बहा।"},
            {"character": "VIKRAM", "text": "लेकिन मंगल ने ताक़त मिलते ही अहंकार में बेगुनाहों पर ज़ुल्म किया और न्याय को कुचला!"},
            {"character": "VIKRAM", "text": "याद रख बेताल — लोभ सिर्फ़ धन चुराता है, पर अंधी ताक़त पूरे समाज का न्याय मिटा देती है। इसलिए मौत की सज़ा का असली हक़दार मंगल ही है!"},
            {"character": "BETAL", "text": "वाह विक्रम! क्या न्याय किया है... बिल्कुल सही जवाब! पर तू फिर बोल पड़ा राजा... मैं चला!"},
            {"character": "NARRATOR", "text": "और बेताल उड़कर फिर उसी पीपल के पेड़ पर जा लटका... विक्रम भी मुस्कुराते हुए लौट पड़े।"},
            {"character": "NARRATOR", "text": "अगली कहानी... चिता से ज़िंदा लौटी एक राजकुमारी और उसके तीन प्रेमी — असली पति कौन? अभी फ़ॉलो करें, कल मिलते हैं!"},
        ],
    },
    {
        "story_key": "chita_se_lauti_jaan",
        "title": "Chita Se Lauti Jaan",
        "hindi_title": "चिता से लौटी जान",
        "yt_title_part1": "Chita Se Zinda Lauti Rajkumari: Pati Kaun? #shorts",
        "yt_title_part2": "Vikram Ka Nyay: 3 Premi Mein Asli Pati! #shorts",
        "thumb_text_part1": "CHITA SE ZINDA",
        "thumb_text_part2": "KAUN HOGA PATI",
        "moral": "जो जीवन देता है वह पिता समान है, जो अस्थियाँ बहाए वह पुत्र समान; जो राख से भी साथ न छोड़े वही सच्चा पति है।",
        "scene_theme": "scholars",
        "options": ["1. PAHLA — CHITA KE PAAS", "2. DOOSRA — GANGA ASTHIYAN", "3. TEESRA — JEEVAN DAAN"],
        "next_teaser_hi": "अगली कहानी — महल से चोरी हुआ रानी का हार और एक बेगुनाह की सज़ा! अभी फ़ॉलो करें!",
        "next_teaser_hinglish": "Agli kahani — rani ka chori hua haar aur ek begunah ki saza! Follow karo!",
        "captions_part1_hinglish": [
            "Kya hoga agar *3 aashiq* milkar *mar chuki Rajkumari* ko zinda kar dein... phir woh *kiski patni* banegi?",
            "Ghane jungle ka *sannata...* Raja *Vikram* ne phir *Betal* ko kandhe par laada.",
            "Sun *Vikram...* aaj ek aisi paheli, jismein *maut ke baad bhi* pyar ki pariksha hui!",
            "Ek sundar *Rajkumari* ke *teen sacche premi* the — har koi usse beinteha chahta tha.",
            "Par *shaadi se pahle* hi ek *zehreele saamp* ke dasne se Rajkumari ki *achanak maut* ho gayi.",
            "Poora rajmahal *shok mein doob gaya...* aur teenon premi chita ke paas *bilakh-bilakh* kar rone lage.",
            "Chita bujhne ke baad... *pahle premi* ne kaha — *ab mera jeevan yahin khatam!*",
            "Woh uski *chita ki raakh* ke paas ek *jhopdi banakar* hamesha ke liye baith gaya.",
            "*Doosre premi* ne uski *asthiyan* sametin aur bola — *main ise moksh dilaoonga!*",
            "Woh *tirth-tirth bhatakta* hua *Ganga* mein asthiyan pravahit karne nikal pada.",
            "Aur *teesra premi* chupchaap *Himalaya* gaya — usne barson tap karke *Sanjeevani Mantra* seekha!",
            "Mahino baad woh *wapas lauta...* chita ki raakh par mantra phoonka, aur *Rajkumari phir zinda* ho gayi!",
            "Ab *teenon premi* khade hain — har ek kehta hai, *is par sirf mera haq hai!*",
            "Bol *Vikram!* Us *zinda lauti Rajkumari* ka *asli pati* kaun hoga? *1. Pahla,* *2. Doosra,* ya *3. Teesra?*",
            "Yaad rakh... jawab jaante hue *chup raha,* to tere *sir ke hazaar tukde!*",
            "Aap kise chunenge — *Pahla, Doosra ya Teesra?* *Comment karo...* jawab milega *Part 2 mein!*",
        ],
        "captions_part2_hinglish": [
            "Bol *Vikram...* chita se *zinda lauti* us *Rajkumari* ka *asli pati* aakhir kaun hoga?",
            "*1. Pahla* jo raakh ke paas baitha... *2. Doosra* jo asthiyan bahane gaya... ya *3. Teesra* jisne zinda kiya?",
            "Raja *Vikram* ne muskurakar *gambhirta* se uttar diya —",
            "Sun *Betal...* *teesre premi* ne *Sanjeevani Mantra* se Rajkumari ko *naya janm* diya — jo jeevan de, woh *pita samaan* hai!",
            "Aur *doosre premi* ne uski *asthiyan Ganga* mein bahakar *putra ka dharm* nibhaya — woh uska *putra samaan* hua!",
            "Lekin *pahla premi* bina kisi umeed ke, *raakh se lipat kar* ant tak wahin baitha raha...",
            "Jo *mrityu ke baad bhi* saath na chhode, wahi *saccha jeevansathi aur pati* hai — asli haq *pahle premi* ka hai!",
            "*Adbhut Vikram!* Kya *gyaan* hai! Par tu phir *bol pada raja...* ab *main chala!*",
            "Aur *Betal* udkar *peepal* par ja latka... *Vikram* talwar sambhalte laut pade.",
            "*Agli kahani...* rani ka *chori hua haar* aur ek *begunah daasi* ki saza! *Follow karo!*",
        ],
        "part_01": [
            {"character": "NARRATOR", "text": "क्या होगा अगर तीन आशिक मिलकर मर चुकी राजकुमारी को ज़िंदा कर दें... फिर वह किसकी पत्नी बनेगी?"},
            {"character": "NARRATOR", "text": "घने जंगल का सन्नाटा... राजा विक्रम ने फिर बेताल को कंधे पर लादा।"},
            {"character": "BETAL", "text": "सुन विक्रम... आज एक ऐसी पहेली, जिसमें मौत के बाद भी प्यार की परीक्षा हुई!"},
            {"character": "NARRATOR", "text": "एक सुंदर राजकुमारी के तीन सच्चे प्रेमी थे — हर कोई उसे बेइंतहा चाहता था।"},
            {"character": "NARRATOR", "text": "पर शादी से पहले ही एक ज़हरीले साँप के डसने से राजकुमारी की अचानक मृत्यु हो गई।"},
            {"character": "NARRATOR", "text": "पूरा राजमहल शोक में डूब गया... और तीनों प्रेमी चिता के पास बिलख-बिलख कर रोने लगे।"},
            {"character": "NARRATOR", "text": "चिता बुझने के बाद पहले प्रेमी ने कहा — अब मेरा जीवन यहीं ख़त्म!"},
            {"character": "NARRATOR", "text": "वह उसकी चिता की राख के पास एक झोपड़ी बनाकर हमेशा के लिए वहीं बस गया।"},
            {"character": "NARRATOR", "text": "दूसरे प्रेमी ने उसकी अस्थियाँ समेटीं और बोला — मैं इसे मोक्ष दिलाऊँगा!"},
            {"character": "NARRATOR", "text": "वह तीर्थ-तीर्थ भटकता हुआ गंगा में अस्थियाँ प्रवाहित करने निकल पड़ा।"},
            {"character": "NARRATOR", "text": "और तीसरा प्रेमी चुपचाप हिमालय गया — उसने बरसों तप करके संजीवनी मंत्र सीखा!"},
            {"character": "NARRATOR", "text": "महीनों बाद वह लौटा... चिता की राख पर मंत्र फूँका, और राजकुमारी फिर ज़िंदा हो उठी!"},
            {"character": "NARRATOR", "text": "अब तीनों प्रेमी आमने-सामने हैं — हर कोई कहता है, इस पर सिर्फ़ मेरा हक़ है!"},
            {"character": "BETAL", "text": "बोल विक्रम! उस ज़िंदा लौटी राजकुमारी का असली पति कौन होगा? पहला... दूसरा... या तीसरा?"},
            {"character": "BETAL", "text": "याद रख... जवाब जानते हुए चुप रहा, तो तेरे सिर के हज़ार टुकड़े!"},
            {"character": "NARRATOR", "text": "आप किसे चुनेंगे — पहला, दूसरा या तीसरा? कमेंट करो... कल मिलेगा विक्रम का फैसला!"},
        ],
        "part_02": [
            {"character": "BETAL", "text": "बोल विक्रम... चिता से ज़िंदा लौटी उस राजकुमारी का असली पति आखिर कौन होगा?"},
            {"character": "BETAL", "text": "पहला जो राख के पास बैठा... दूसरा जो अस्थियाँ बहाने गया... या तीसरा जिसने ज़िंदा किया?"},
            {"character": "NARRATOR", "text": "राजा विक्रम ने मुस्कुराकर गंभीरता से उत्तर दिया —"},
            {"character": "VIKRAM", "text": "सुन बेताल... तीसरे प्रेमी ने संजीवनी मंत्र से राजकुमारी को नया जन्म दिया — जो जीवन देता है, वह पिता समान होता है!"},
            {"character": "VIKRAM", "text": "और दूसरे प्रेमी ने उसकी अस्थियाँ गंगा में बहाकर पुत्र का धर्म निभाया — इसलिए वह उसके पुत्र समान हुआ!"},
            {"character": "VIKRAM", "text": "लेकिन पहला प्रेमी बिना किसी उम्मीद के, उसकी राख से लिपटकर अंत तक वहीं बैठा रहा..."},
            {"character": "VIKRAM", "text": "जो मृत्यु के बाद भी साथ न छोड़े, वही सच्चा जीवनसाथी और पति है — इसलिए असली हक़ पहले प्रेमी का है!"},
            {"character": "BETAL", "text": "अद्भुत विक्रम! क्या ज्ञान है! पर तू फिर बोल पड़ा राजा... मैं चला!"},
            {"character": "NARRATOR", "text": "और बेताल उड़कर फिर पीपल पर जा लटका... विक्रम तलवार सँभालते लौट पड़े।"},
            {"character": "NARRATOR", "text": "अगली कहानी... महल से चोरी हुआ रानी का हार और एक बेगुनाह दासी की सज़ा! अभी फ़ॉलो करें!"},
        ],
    },
    {
        "story_key": "asli_chor_ka_nyay",
        "title": "Rani Ka Haar Aur Nyay",
        "hindi_title": "रानी का हार और सच्चा न्याय",
        "yt_title_part1": "Rani Ka Haar Chori: Asli Paapi Kaun? #shorts",
        "yt_title_part2": "Vikram Ka Nyay: Raja Ya Mantri Doshi? #shorts",
        "thumb_text_part1": "BEGUNAH KO SAZA",
        "thumb_text_part2": "RAJA BADA PAAPI",
        "moral": "बिना सबूत जल्दबाज़ी में दिया गया दंड, अपराध से भी बड़ा अन्याय होता है।",
        "scene_theme": "palace",
        "options": ["1. MANTRI — HAAR CHHUPAYA", "2. RAJA — BINA JAANCH SAZA", "3. DAASI — KHUD BEGUNAH"],
        "next_teaser_hi": "अगली कहानी — अंधे गुरु की आँखें या मरती माँ की साँसें? अभी फ़ॉलो करें!",
        "next_teaser_hinglish": "Agli kahani — andhe guru ki aankhein ya maa ki saansein! Follow karo!",
        "captions_part1_hinglish": [
            "Agar ek *begunah daasi* ko jhoothi chori mein *jail* ho jaye... par *asli chor* khud darbar mein ho, to bada paapi kaun?",
            "Kaali raat... *Vikram* ne *Betal* ko kandhe par laada aur shmashan paar karne lage.",
            "Sun *Vikram...* aaj ek aisi kahani, jahan *nyay ke sinhasan* se hi *anyay* ho gaya!",
            "Ek rajmahal se *maharani ka heere ka haar* achanak gayab ho gaya.",
            "Raja ne *talashi* ka hukm diya... aur haar ek *gareeb daasi* ki jhopdi se mila!",
            "Daasi *ro-ro kar* boli — *maharaj main nirdosh hoon, kisi ne mujhe phansaya hai!*",
            "Par *krodhit raja* ne ek na suni... bina kisi jaanch ke use *kaala-paani ki saza* suna di!",
            "Mahino baad *sach khula* — *Mahamantri* ne khud purani ranjish mein haar daasi ke ghar chhupaya tha!",
            "Ab *daasi* ka parivar toot chuka tha... aur poora darbar *sann* reh gaya.",
            "Bol *Vikram!* Is *mahapaap* ka sabse bada doshi kaun? *1. Dhokhebaaz Mantri,* ya *2. Bina Jaanch Saza Dene Wala Raja?*",
            "Yaad rakh... jawab jaante hue *chup raha,* to tere *sir ke hazaar tukde!*",
            "Aapki nazar mein bada paapi kaun — *Mantri ya Raja?* *Comment karo...* jawab *Part 2 mein!*",
        ],
        "captions_part2_hinglish": [
            "Bol *Vikram...* us *begunah daasi* ke aansuon ka sabse bada gunehgar *Mantri* tha ya khud *Raja?*",
            "*1. Mantri* jisne ranjish mein haar chhupaya... ya *2. Raja* jisne bina jaanch ke saza sunayi?",
            "Raja *Vikram* ne *dridh swar* mein faisla sunaya —",
            "Sun *Betal...* *Mantri* ne dwesh aur lobh mein chori ki, jo ek *vyaktigat apradh* tha — jaise koi bhi chor karta hai.",
            "Lekin *Raja* to poore rajya ke *nyay ka rakshak* hota hai! Usne bina saboot ek *begunah* ko dand dekar *sinhasan kalankit* kiya!",
            "Bina jaanch jaldbaazi mein diya gaya dand *chori se bhi bada paap* hai — asli bada doshi *khud Raja* hai!",
            "*Sateek uttar rajan!* Par tera *maun* phir toot gaya... ab *main chala peepal par!*",
            "*Agli kahani...* andhe *guru ki aankhein* ya marti *maa ki saansein?* *Follow karo!*",
        ],
        "part_01": [
            {"character": "NARRATOR", "text": "अगर एक बेगुनाह दासी को झूठी चोरी में जेल हो जाए... पर असली चोर खुद राजदरबार में बैठा हो, तो बड़ा पापी कौन?"},
            {"character": "NARRATOR", "text": "काली रात... राजा विक्रम ने बेताल को कंधे पर लादा और श्मशान पार करने लगे।"},
            {"character": "BETAL", "text": "सुन विक्रम... आज एक ऐसी कहानी, जहाँ न्याय के सिंहासन से ही सबसे बड़ा अन्याय हो गया!"},
            {"character": "NARRATOR", "text": "एक राजमहल से महारानी का हीरों का हार अचानक गायब हो गया।"},
            {"character": "NARRATOR", "text": "राजा ने तलाशी का हुक्म दिया... और वह हार एक गरीब दासी की झोपड़ी से बरामद हुआ!"},
            {"character": "NARRATOR", "text": "दासी रो-रो कर बोली — महाराज मैं निर्दोष हूँ, किसी ने मुझे फँसाया है!"},
            {"character": "NARRATOR", "text": "पर क्रोधित राजा ने एक न सुनी... बिना किसी जाँच के उसे आजीवन कारागार की सज़ा सुना दी!"},
            {"character": "NARRATOR", "text": "महीनों बाद सच खुला — महामंत्री ने ख़ुद पुरानी रंजिश में हार दासी के घर छुपाया था!"},
            {"character": "NARRATOR", "text": "तब तक दासी का परिवार उजड़ चुका था... और पूरा दरबार सन्न रह गया।"},
            {"character": "BETAL", "text": "बोल विक्रम! इस अन्याय का सबसे बड़ा पापी कौन? धोखेबाज़ मंत्री... या बिना जाँच सज़ा देने वाला राजा?"},
            {"character": "BETAL", "text": "याद रख... जवाब जानते हुए चुप रहा, तो तेरे सिर के हज़ार टुकड़े!"},
            {"character": "NARRATOR", "text": "आपकी नज़र में बड़ा दोषी कौन है — मंत्री या राजा? कमेंट करो... जवाब पार्ट टू में!"},
        ],
        "part_02": [
            {"character": "BETAL", "text": "बोल विक्रम... उस बेगुनाह दासी के आँसुओं का बड़ा गुनहगार मंत्री था या खुद राजा?"},
            {"character": "BETAL", "text": "मंत्री जिसने रंजिश में हार छुपाया... या राजा जिसने बिना सबूत सज़ा सुनाई?"},
            {"character": "NARRATOR", "text": "राजा विक्रम ने दृढ़ स्वर में फैसला सुनाया —"},
            {"character": "VIKRAM", "text": "सुन बेताल... मंत्री ने द्वेष और लोभ में अपराध किया, जैसा कोई भी सामान्य अपराधी करता है।"},
            {"character": "VIKRAM", "text": "लेकिन राजा तो पूरे राज्य के न्याय का रक्षक होता है! उसने बिना सच जाने सज़ा सुनाकर पूरे न्याय के सिंहासन को कलंकित किया!"},
            {"character": "VIKRAM", "text": "बिना सबूत जल्दबाज़ी में दिया गया दंड अपराध से भी बड़ा पाप है — इसलिए बड़ा दोषी खुद राजा है!"},
            {"character": "BETAL", "text": "सटीक उत्तर राजन! पर तेरा मौन फिर टूट गया... मैं चला पीपल पर!"},
            {"character": "NARRATOR", "text": "अगली कहानी... अंधे गुरु की आँखें या मरती माँ की साँसें? धर्मसंकट की अगली परीक्षा के लिए अभी फ़ॉलो करें!"},
        ],
    },
    {
        "story_key": "andhe_guru_ka_vardaan",
        "title": "Guru Dakshina Ka Rahasya",
        "hindi_title": "गुरु दक्षिणा का रहस्य",
        "yt_title_part1": "Andhe Guru Ki Aankhein Ya Maa Ki Jaan? #shorts",
        "yt_title_part2": "Vikram Ka Jawaab: Guru Ya Maa? #shorts",
        "thumb_text_part1": "EK HI VARDAAN",
        "thumb_text_part2": "MAA KI RAKSHA",
        "moral": "प्राणों की रक्षा ही हर धर्म की जड़ है; जीवन रहेगा तभी सेवा और भक्ति संभव है।",
        "scene_theme": "jungle",
        "options": ["1. GURU KI AANKHEIN", "2. MAA KI JAAN", "3. DONO TYAG DE"],
        "next_teaser_hi": "अगली कहानी — आधी रात वैद्य के दरवाज़े पर आया उसका सबसे बड़ा दुश्मन! अभी फ़ॉलो करें!",
        "next_teaser_hinglish": "Agli kahani — aadhi raat vaidya ke ghar aaya uska dushman! Follow karo!",
        "captions_part1_hinglish": [
            "Agar aapko *sirf ek vardaan* mile — *andhe guru ki aankhein* ya *marti maa ki jaan* — to aap kya chunenge?",
            "Shmashan ke sannate mein *Vikram* ne *Betal* ko kandhe par uthaya.",
            "Sun *Vikram...* aaj ek aisa *dharmsankat,* jismein ek *shishya* ka dil do tukdon mein bant gaya!",
            "Ek *garib shishya* ne barson apne *netraheen guru* ki niswarth seva ki.",
            "Uski *tapasya* se prasann hokar ek raat *devta* prakat hue... aur bole, *maang beta ek vardaan!*",
            "Par theek usi raat... ghar par uski *boodhi maa* mrityushaiya par aakhiri saansein gin rahi thi!",
            "Devta ne kaha — *vardaan sirf ek milega! Ya guru ki roshni maang le, ya maa ke praan bacha le!*",
            "Guru ki *aankhein* maange to *maa maregi...* aur *maa* bachaye to guru *zindagi bhar andhe* rahenge!",
            "Bol *Vikram!* Aise *kathin waqt* mein shishya ka saccha dharm kya kehta hai? *1. Guru,* ya *2. Maa?*",
            "Chup raha to *sir ke hazaar tukde!* Aap hote to kya chunte? *Comment karo...* jawab *Part 2 mein!*",
        ],
        "captions_part2_hinglish": [
            "Bolo *Vikram...* us *dharmsankat* mein shishya ko *guru ki aankhein* maangni thi ya *maa ki jaan?*",
            "Raja *Vikram* ne *karuna aur vivek* se kaha —",
            "Sun *Betal...* *netraheen* hokar bhi manushya ka jeevan aur seva chal sakti hai, par *saans rukne* par sab khatam!",
            "Aur *saccha guru* to khud jeevan ka rakshak hota hai — woh kabhi nahi chahega ki uski roshni ke liye *kisi maa ke praan* jayein.",
            "Isliye *maa ke praan bachana* hi sabse bada kartavya aur dharm hai!",
            "*Wah Vikram!* Lajawab uttar! Par tu phir *bol pada raja...* main chala!",
            "*Agli kahani...* aadhi raat *vaidya* ke darwaze par aaya uska *sabse bada dushman!* *Follow karo!*",
        ],
        "part_01": [
            {"character": "NARRATOR", "text": "अगर आपके पास सिर्फ़ एक वरदान हो — अंधे गुरु की आँखें या मरती माँ की जान — तो आप क्या चुनेंगे?"},
            {"character": "NARRATOR", "text": "श्मशान के सन्नाटे में राजा विक्रम ने बेताल को कंधे पर उठाया।"},
            {"character": "BETAL", "text": "सुन विक्रम... आज एक ऐसा धर्मसंकट, जिसमें एक शिष्य का दिल दो टुकड़ों में बँट गया!"},
            {"character": "NARRATOR", "text": "एक गरीब शिष्य ने बरसों अपने नेत्रहीन गुरु की निस्वार्थ सेवा की।"},
            {"character": "NARRATOR", "text": "उसकी तपस्या से प्रसन्न होकर एक रात देवता प्रकट हुए और बोले — माँग बेटा, कोई एक वरदान!"},
            {"character": "NARRATOR", "text": "पर ठीक उसी रात घर पर उसकी बूढ़ी माँ मृत्युशैया पर आखिरी साँसें गिन रही थी!"},
            {"character": "NARRATOR", "text": "देवता ने कहा — वरदान एक ही मिलेगा! या गुरु को रोशनी दे दे, या माँ की जान बचा ले!"},
            {"character": "NARRATOR", "text": "गुरु की आँखें माँगे तो माँ मरेगी... और माँ को बचाए तो गुरु जीवन भर अंधे रहेंगे!"},
            {"character": "BETAL", "text": "बोल विक्रम! ऐसे कठिन समय में शिष्य को क्या चुनना चाहिए? गुरु की आँखें... या माँ के प्राण?"},
            {"character": "NARRATOR", "text": "चुप रहा तो सिर के टुकड़े! आप होते तो क्या चुनते? कमेंट करो... जवाब पार्ट टू में!"},
        ],
        "part_02": [
            {"character": "BETAL", "text": "बोल विक्रम... उस धर्मसंकट में शिष्य को गुरु की दृष्टि माँगनी चाहिए थी या अपनी माँ के प्राण?"},
            {"character": "NARRATOR", "text": "राजा विक्रम ने करुणा और विवेक से कहा —"},
            {"character": "VIKRAM", "text": "सुन बेताल... नेत्रहीन होकर भी मनुष्य का जीवन और सेवा चल सकती है, पर साँसें रुक गईं तो कुछ शेष नहीं रहता!"},
            {"character": "VIKRAM", "text": "और सच्चा गुरु तो स्वयं जीवन का रक्षक होता है — वह कभी नहीं चाहेगा कि उसकी रोशनी के लिए किसी माँ की जान जाए।"},
            {"character": "VIKRAM", "text": "इसलिए अपनी माँ के प्राण बचाना ही सबसे बड़ा कर्तव्य और धर्म है!"},
            {"character": "BETAL", "text": "वाह विक्रम! लाजवाब उत्तर! पर तू फिर बोल पड़ा राजा... मैं चला!"},
            {"character": "NARRATOR", "text": "अगली कहानी... आधी रात वैद्य के दरवाज़े पर आया उसका सबसे बड़ा दुश्मन! अभी फ़ॉलो करें!"},
        ],
    },
    {
        "story_key": "do_bhai_ek_vaidya",
        "title": "Vaidya Ki Pariksha",
        "hindi_title": "वैद्य की परीक्षा",
        "yt_title_part1": "Aadhi Raat Ghar Aaya Dushman: Badla Ya Dharm? #shorts",
        "yt_title_part2": "Vikram Ka Jawaab: Vaidya Ka Asli Farz! #shorts",
        "thumb_text_part1": "DUSHMAN KI JAAN",
        "thumb_text_part2": "SHAPATH KA DHARM",
        "moral": "कर्तव्य के समय व्यक्तिगत शत्रुता को भूल जाना ही सच्चे कर्मयोगी की पहचान है।",
        "scene_theme": "palace",
        "options": ["1. BADLA — MARNE DE", "2. DHARM — JAAN BACHAYE", "3. GHAR SE NIKALE"],
        "next_teaser_hi": "अगली कहानी — सच बोलने पर हिरण की जान जाए तो क्या करें? अभी फ़ॉलो करें!",
        "next_teaser_hinglish": "Agli kahani — sach bolne par hiran ki jaan jaye to kya karein? Follow karo!",
        "captions_part1_hinglish": [
            "Jis *dushman* ne aapka *ghar ujada* ho... woh aadhi raat *ghayal* hokar aapke darwaze par gire, to aap kya karenge?",
            "Kaali raat mein *Vikram* ne *Betal* ko kandhe par laada.",
            "Sun *Vikram...* ek *imaandar vaidya* ke darwaze par aadhi raat ek *lahuluhan ajnabi* madad maangne aaya.",
            "Jaise hi *diya* ki roshni mein *chehra* dikha — vaidya ke *haath kaamp* gaye!",
            "Yeh wohi *krur apradhi* tha jisne saalon pahle uska *poora parivar barbad* kiya tha!",
            "Aaj us *dushman* ki saansein sirf vaidya ki *ek dawai* par tiki thin... aur koi paas nahi tha.",
            "Bol *Vikram!* Vaidya apna *badla* lekar use marne de... ya apna *dharm* nibha kar uski jaan bachaye?",
            "Chup raha to *sir ke tukde!* *Badla ya Insaniyat?* *Comment karo...* jawab *Part 2 mein!*",
        ],
        "captions_part2_hinglish": [
            "Bolo *Vikram...* kya *vaidya* ko apne sabse bade *dushman ki jaan* bachani chahiye?",
            "Raja *Vikram* ne *shant swar* mein kaha —",
            "Sun *Betal...* *vaidya ki shapath* shatru aur mitra mein *bhed nahi karti!*",
            "Chikitsa ke waqt saamne sirf ek *rogi* hota hai, koi purana *bair* nahi.",
            "Dand dena *samay aur nyay* ka kaam hai, par *praan bachana* hi vaidya ka sabse bada dharm hai!",
            "*Wah Vikram!* Tere *gyaan* ko maan gaye... par tu phir *bol pada raja,* main chala!",
            "*Agli kahani...* jab *sach bolne* se kisi *begunah ki jaan* khatre mein pad jaye! *Follow karo!*",
        ],
        "part_01": [
            {"character": "NARRATOR", "text": "जिस दुश्मन ने आपका सब कुछ छीन लिया... वही आधी रात घायल होकर आपके दरवाज़े पर गिरे, तो आप क्या करेंगे?"},
            {"character": "NARRATOR", "text": "काली रात में राजा विक्रम ने बेताल को कंधे पर लादा।"},
            {"character": "BETAL", "text": "सुन विक्रम... एक ईमानदार वैद्य के द्वार पर आधी रात एक लहूलुहान आदमी मदद माँगने आया।"},
            {"character": "NARRATOR", "text": "जैसे ही दीये की रोशनी में चेहरा दिखा — वैद्य के हाथ काँप गए!"},
            {"character": "NARRATOR", "text": "यह वही क्रूर अपराधी था जिसने सालों पहले उसका पूरा परिवार उजाड़ा था!"},
            {"character": "NARRATOR", "text": "आज उस दुश्मन की साँसें सिर्फ़ वैद्य की एक दवा पर टिकी थीं... और आसपास कोई नहीं था।"},
            {"character": "BETAL", "text": "बोल विक्रम — वैद्य बदला लेकर उसे मरने दे, या अपना धर्म निभाकर उसका इलाज करे?"},
            {"character": "NARRATOR", "text": "चुप रहा तो सिर के टुकड़े! बदला या इंसानियत? कमेंट करो... जवाब पार्ट टू में!"},
        ],
        "part_02": [
            {"character": "BETAL", "text": "बोल विक्रम — उस वैद्य को अपने दुश्मन को मरने देना चाहिए था या बचाना चाहिए था?"},
            {"character": "NARRATOR", "text": "राजा विक्रम ने शांत स्वर में कहा —"},
            {"character": "VIKRAM", "text": "सुन बेताल — वैद्य की शपथ मित्र और शत्रु में भेद नहीं करती!"},
            {"character": "VIKRAM", "text": "चिकित्सा के समय सामने केवल एक रोगी होता है, पुराना बैर नहीं।"},
            {"character": "VIKRAM", "text": "दंड देना समय और न्याय का काम है — पर प्राण बचाना ही वैद्य का सबसे बड़ा धर्म है!"},
            {"character": "BETAL", "text": "वाह विक्रम! तेरे ज्ञान को मान गए... पर तू फिर बोल पड़ा राजा, मैं चला!"},
            {"character": "NARRATOR", "text": "अगली कहानी — जब सच बोलने से किसी बेगुनाह की जान ख़तरे में पड़ जाए! अभी फ़ॉलो करें!"},
        ],
    },
    {
        "story_key": "jhooth_jisne_jaan_bachayi",
        "title": "Satya Ya Karuna",
        "hindi_title": "सत्य या करुणा",
        "yt_title_part1": "Sach Bolo To Maut, Jhooth Bolo To Paap! #shorts",
        "yt_title_part2": "Vikram Ka Faisla: Satya Ya Karuna? #shorts",
        "thumb_text_part1": "SACH YA JAAN",
        "thumb_text_part2": "KARUNA HI DHARM",
        "moral": "जहाँ निर्दोष के प्राण संकट में हों, वहाँ प्राणों की रक्षा करना ही सबसे बड़ा सत्य है।",
        "scene_theme": "jungle",
        "options": ["1. SACH — HIRAN MAREGA", "2. KARUNA — JAAN BACHAYE", "3. MAUN RAHE"],
        "next_teaser_hi": "अगली नई रहस्यमयी कहानी के लिए अभी फ़ॉलो करें!",
        "next_teaser_hinglish": "Agli nayi rahasyamayi kahani ke liye abhi follow karein!",
        "captions_part1_hinglish": [
            "Agar aapke *sach bolne* se kisi *nirdosh ki jaan* chali jaye... to kya aap phir bhi *sach bolenge?*",
            "Peepal ke neeche *Betal* ne ek aisi paheli chhedi jisne sabko sochne par majboor kar diya...",
            "Ek *tapasvi sadhu* ne jeevan bhar kabhi *jhooth na bolne* ki kathor pratigya li thi.",
            "Ek din ek *ghayal hiran* daudta hua unki kutiya ke peeche aakar chhup gaya...",
            "Peeche se *krur shikari* talwar liye aaya aur garja — *bata sadhu, hiran kidhar bhaga?*",
            "Bol *Vikram!* *Sach* bole to hiran marega... *jhooth* bole to tapasya tootegi — sadhu kya kare?",
            "Chup raha to *sir ke tukde!* *Sach ya Karuna?* *Comment karo...* jawab *Part 2 mein!*",
        ],
        "captions_part2_hinglish": [
            "Bolo *Vikram...* us *shikari* ke saamne sadhu ko *sach bolna* tha ya *jeevan bachana* tha?",
            "Raja *Vikram* ne *spasht swar* mein kaha —",
            "Sun *Betal...* jis *satya* se kisi *nirdosh ki hatya* ho, woh satya nahi balki *sabse bada adharm* hai!",
            "Shastra kehte hain — vaani ka upyog *raksha* ke liye hona chahiye, *vinash* ke liye nahi.",
            "Isliye *praanon ki raksha* ke liye karuna ya yukti chunna hi *sabse bada satya* hai!",
            "*Adbhut uttar rajan!* Par tera *maun* phir bhang hua... main chala!",
            "Agli nayi *rahasyamayi kahani* ke liye abhi *follow karein!* *Kal milte hain!*",
        ],
        "part_01": [
            {"character": "NARRATOR", "text": "अगर आपके सच बोलने से किसी बेगुनाह की जान चली जाए... तो क्या आप फिर भी सच बोलेंगे?"},
            {"character": "NARRATOR", "text": "पीपल के नीचे बेताल ने एक ऐसी पहेली छेड़ी जिसने सबको सोचने पर मजबूर कर दिया..."},
            {"character": "BETAL", "text": "सुन विक्रम — एक तपस्वी साधु ने जीवन भर कभी झूठ न बोलने की कठोर कसम खाई थी।"},
            {"character": "NARRATOR", "text": "एक दिन एक घायल हिरण भागकर उनकी कुटिया के पीछे छिप गया..."},
            {"character": "NARRATOR", "text": "तभी ख़ूँख़ार शिकारी तलवार लिए आ पहुँचा और गरजा — बता साधु, हिरण किधर भागा?"},
            {"character": "BETAL", "text": "बोल विक्रम — सच बोले तो हिरण मरेगा, और झूठ बोले तो बरसों की तपस्या टूटेगी! तपस्वी क्या करे?"},
            {"character": "NARRATOR", "text": "चुप रहा तो सिर के टुकड़े! सच या करुणा? कमेंट करो... जवाब पार्ट टू में!"},
        ],
        "part_02": [
            {"character": "BETAL", "text": "बोल विक्रम — उस शिकारी के सामने साधु को सच बोलना चाहिए था या जीवन बचाना चाहिए था?"},
            {"character": "NARRATOR", "text": "राजा विक्रम ने स्पष्ट स्वर में कहा —"},
            {"character": "VIKRAM", "text": "सुन बेताल — जिस सत्य से किसी निर्दोष की हत्या हो, वह सत्य नहीं बल्कि सबसे बड़ा अधर्म है!"},
            {"character": "VIKRAM", "text": "शास्त्र कहते हैं — वाणी का उपयोग रक्षा के लिए होना चाहिए, विनाश के लिए नहीं।"},
            {"character": "VIKRAM", "text": "प्राणों की रक्षा के लिए करुणा या युक्ति चुनना ही सबसे बड़ा सत्य और धर्म है!"},
            {"character": "BETAL", "text": "अद्भुत उत्तर राजन! पर तेरा मौन फिर भंग हुआ... मैं चला!"},
            {"character": "NARRATOR", "text": "अगली नई रहस्यमयी कहानी के लिए अभी फ़ॉलो करें... कल मिलते हैं!"},
        ],
    },
]


def _word_count(lines: list[dict[str, str]]) -> int:
    return sum(len(line["text"].split()) for line in lines)


def validate_story_lines(data: Any, require_question: bool = True) -> list[dict[str, str]]:
    """
    Strictly validate and normalize story JSON data.
    Must be a non-empty list of {"character": "NARRATOR"|"VIKRAM"|"BETAL", "text": "..."}.
    """
    if isinstance(data, dict):
        for key in ("lines", "dialogue", "script", "story"):
            if isinstance(data.get(key), list):
                data = data[key]
                break

    if not isinstance(data, list) or not data:
        raise ValueError("Story JSON must be a non-empty JSON array of {character, text} objects.")

    cleaned: list[dict[str, str]] = []
    has_betal_question = False

    for idx, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Line {idx} must be a JSON object.")
        char = str(item.get("character", "")).strip().upper()
        if char not in VALID_CHARACTERS:
            raise ValueError(f"Line {idx} invalid character '{char}'. Must be one of {VALID_CHARACTERS}.")
        text = str(item.get("text", "")).strip()
        if not text:
            raise ValueError(f"Line {idx} has empty 'text'.")
        if BRACKET_CUE_RE.search(text):
            raise ValueError(f"Line {idx} contains ElevenLabs-style bracket tag; remove [tags].")
        if not DEVANAGARI_RE.search(text):
            raise ValueError(f"Line {idx} text must be in Hindi Devanagari script.")

        if char == "BETAL" and ("?" in text or "？" in text):
            has_betal_question = True

        cleaned.append({"character": char, "text": text})

    if require_question and not has_betal_question:
        raise ValueError("Part 1 story must contain at least one BETAL question ending with '?'.")

    return cleaned


def _load_used_keys() -> set[str]:
    used: set[str] = set()
    if USED_REGISTRY.exists():
        try:
            raw = json.loads(USED_REGISTRY.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                used.update(str(x) for x in raw)
            elif isinstance(raw, dict):
                used.update(str(x) for x in raw.get("used_keys", []))
        except Exception:
            pass

    if SCRIPTS_DIR.exists():
        for meta_file in SCRIPTS_DIR.glob("Story_*/story_meta.json"):
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                if meta.get("story_key"):
                    used.add(str(meta["story_key"]))
            except Exception:
                pass
    return used


def _save_used_key(story_key: str) -> None:
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    used = sorted(_load_used_keys() | {story_key})
    USED_REGISTRY.write_text(
        json.dumps({"used_keys": used}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def next_story_id() -> str:
    """Return next Story_XX folder id that does not yet have BOTH part_01.mp4 and part_02.mp4 exported."""
    completed: set[int] = set()
    if EXPORTS_DIR.exists():
        for d in EXPORTS_DIR.iterdir():
            if d.is_dir() and re.match(r"^Story_(\d+)$", d.name):
                num = int(d.name.split("_")[1])
                has_two_parts = (d / "part_01.mp4").exists() and (d / "part_02.mp4").exists()
                has_single = (d / "story_reel.mp4").exists()
                if has_two_parts or has_single:
                    completed.add(num)
    nxt = 1
    while nxt in completed:
        nxt += 1
    return f"Story_{nxt:02d}"


def _generate_story_via_gemini(used_keys: set[str], topic_hint: str = "") -> dict[str, Any] | None:
    """Generate a fresh, unhurried Story-1-grade 2-part Vikram-Betal story JSON using Gemini 4 Hydrogen."""
    api_key = _load_env_key("GEMINI_API_KEY")
    if not api_key:
        return None

    prompt = (
        "Create ONE original, high-retention, viral-paced (40-58s per part) 2-part Vikram-Betal Hindi moral dilemma story for vertical Instagram Reels / YouTube Shorts.\n"
        f"Already used story_keys (do NOT repeat these themes): {sorted(used_keys)}\n"
        + (f"Requested theme/topic: {topic_hint}\n" if topic_hint else "")
        + """
STRICT VIRAL RULES (40-58s Sweet Spot — High Retention & Comment Velocity):
1. Tight, gripping, zero-filler storytelling with named characters, sharp conflict, and polarizing moral debate:
   - part_01: 9-12 lines (~110-145 Hindi words, strictly 40-58s).
     * Line 1 (0-3s Hook): Start IN MEDIAS RES with a shocking paradox, life-or-death stakes, or curiosity question. NEVER start with slow intros like "Ek samay ki baat hai" or "Amavasya ki kaali raat".
     * Line 2 (Early Tease): Betal drops the premise + teases the 3-way choice early ("तीन लोग, एक असली गुनहगार — अंत में बताना तुम्हारा जवाब!").
     * Lines 3-8: Fast, vivid backstory, the exact rule/curse, and each of the 3 characters' shocking action or dialogue.
     * Lines 9-11: Climax + BETAL's 3-option moral dilemma ending with '?' + threat ("चुप रहा तो सिर के हज़ार टुकड़े!") + polarizing Comment CTA ("1, 2 या 3 — कमेंट में बताओ आप किसे सज़ा दोगे!").
   - part_02: 6-8 lines (~80-115 Hindi words, strictly 35-50s).
     * Line 1: BETAL's fast 1-line riddle recap + 3 options ending with '?'.
     * Lines 2-5: VIKRAM's razor-sharp verdict evaluating each option + deep, shareable 1-line moral punchline.
     * Lines 6-8: BETAL praises Vikram and escapes ("वाह विक्रम... मैं चला!") + Betal flies to peepal tree + Next Story Teaser + Follow CTA ("अगली कहानी के लिए अभी फ़ॉलो करें!").
2. Spoken lines MUST be in natural Hindi Devanagari script (NO English bracket tags like [laughs] or <tags>). Write numbers as Hindi words when natural for TTS.
3. Hinglish captions arrays (`captions_part1_hinglish` & `captions_part2_hinglish`) MUST match `part_01` & `part_02` 1-to-1 (exact same length!) with `*asterisks*` around 2-4 key dramatic words per line.
4. `scene_theme` MUST be one of: "matka_full", "lion", "palace", "bhola", "scholars", "jungle".
5. Include `options`: ["1. ...", "2. ...", "3. ..."] (short Roman Hinglish labels <= 26 chars each).
6. Return ONLY valid JSON matching this schema:
{
  "story_key": "snake_case_id",
  "title": "Short English/Hinglish Title",
  "hindi_title": "हिंदी शीर्षक",
  "yt_title_part1": "Catchy YouTube Shorts title <= 55 chars #shorts",
  "yt_title_part2": "Catchy Part 2 YouTube Shorts title <= 55 chars #shorts",
  "thumb_text_part1": "3 WORDS MAX",
  "thumb_text_part2": "3 WORDS MAX",
  "moral": "One-line Hindi moral",
  "scene_theme": "palace",
  "options": ["1. ...", "2. ...", "3. ..."],
  "captions_part1_hinglish": ["..."],
  "captions_part2_hinglish": ["..."],
  "part_01": [{"character": "NARRATOR|BETAL|VIKRAM", "text": "..."}],
  "part_02": [{"character": "NARRATOR|BETAL|VIKRAM", "text": "..."}]
}"""
    )

    body = {
        "model": "gemini-4-hydrogen",
        "input": [{"type": "user_input", "content": [{"type": "text", "text": prompt}]}],
        "response_format": {"type": "text", "mime_type": "application/json"},
        "store": False,
    }
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/interactions",
        data=json.dumps(body).encode("utf-8"),
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as res:
            resp = json.loads(res.read().decode("utf-8"))
        raw_txt = "".join(
            c.get("text", "")
            for s in resp.get("steps", []) if s.get("type") == "model_output"
            for c in s.get("content", []) if c.get("type") == "text"
        ).strip()
        story = json.loads(raw_txt)
        p1 = validate_story_lines(story["part_01"], require_question=True)
        p2 = validate_story_lines(story["part_02"], require_question=False)
        if len(story.get("captions_part1_hinglish", [])) != len(p1) or len(story.get("captions_part2_hinglish", [])) != len(p2):
            raise ValueError("Hinglish caption count does not match spoken line count 1-to-1.")
        return story
    except Exception as exc:
        print(f"[WARN] Gemini story generation failed ({exc}); falling back to STORY_BANK.")
        return None


def pick_next_story(mark_used: bool = True, prefer_fresh: bool = False, topic_hint: str = "") -> dict[str, Any]:
    """Select the next unused 2-part story from STORY_BANK, or generate a fresh one via Gemini."""
    used = _load_used_keys()
    story: dict[str, Any] | None = None

    if prefer_fresh or topic_hint:
        story = _generate_story_via_gemini(used, topic_hint=topic_hint)

    if story is None:
        candidates = [s for s in STORY_BANK if s["story_key"] not in used]
        if candidates:
            story = candidates[0]
        else:
            story = _generate_story_via_gemini(used, topic_hint=topic_hint)
            if story is None:
                story = STORY_BANK[len(used) % len(STORY_BANK)]

    validate_story_lines(story["part_01"], require_question=True)
    validate_story_lines(story["part_02"], require_question=False)
    if mark_used:
        _save_used_key(story["story_key"])
    return story


def write_story_bundle(
    story_id: str | None = None,
    mark_used: bool = True,
    prefer_fresh: bool = False,
    topic_hint: str = "",
) -> tuple[Path, Path, Path]:
    """Generate and save 2-part bundle (`part_01_script.json`, `part_02_script.json`, `story_meta.json`)."""
    sid = story_id or next_story_id()
    out_dir = SCRIPTS_DIR / sid
    out_dir.mkdir(parents=True, exist_ok=True)

    p1_path = out_dir / "part_01_script.json"
    p2_path = out_dir / "part_02_script.json"
    meta_path = out_dir / "story_meta.json"

    story = pick_next_story(mark_used=mark_used, prefer_fresh=prefer_fresh, topic_hint=topic_hint)
    p1_lines = validate_story_lines(story["part_01"], require_question=True)
    p2_lines = validate_story_lines(story["part_02"], require_question=False)
    cap1 = story.get("captions_part1_hinglish", [])
    cap2 = story.get("captions_part2_hinglish", [])
    if len(cap1) != len(p1_lines):
        raise ValueError(f"captions_part1_hinglish length ({len(cap1)}) != part_01 lines ({len(p1_lines)})")
    if len(cap2) != len(p2_lines):
        raise ValueError(f"captions_part2_hinglish length ({len(cap2)}) != part_02 lines ({len(p2_lines)})")

    p1_path.write_text(json.dumps(p1_lines, ensure_ascii=False, indent=2), encoding="utf-8")
    p2_path.write_text(json.dumps(p2_lines, ensure_ascii=False, indent=2), encoding="utf-8")

    meta = {
        "story_key": story["story_key"],
        "title": story["title"],
        "hindi_title": story["hindi_title"],
        "yt_title_part1": story.get("yt_title_part1", f"{story['title']} (Part 1) #shorts"),
        "yt_title_part2": story.get("yt_title_part2", f"{story['title']} (Part 2) #shorts"),
        "thumb_text_part1": story.get("thumb_text_part1", "ASLI DOSHI KAUN"),
        "thumb_text_part2": story.get("thumb_text_part2", "VIKRAM KA NYAY"),
        "moral": story["moral"],
        "scene_theme": story.get("scene_theme", "palace"),
        "options": story.get("options", []),
        "next_teaser_hi": story.get("next_teaser_hi", ""),
        "next_teaser_hinglish": story.get("next_teaser_hinglish", ""),
        "captions_part1_hinglish": cap1,
        "captions_part2_hinglish": cap2,
        "part_01_word_count": _word_count(p1_lines),
        "part_02_word_count": _word_count(p2_lines),
        "total_word_count": _word_count(p1_lines) + _word_count(p2_lines),
        "part_01_lines": len(p1_lines),
        "part_02_lines": len(p2_lines),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return p1_path, p2_path, meta_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Vikram-Betal 2-Part Hindi Story Generator (Story-1 Grade)")
    parser.add_argument("--story-id", default=None, help="Target Story_XX folder name (e.g. Story_03)")
    parser.add_argument("--validate", default=None, help="Validate an existing JSON file against strict schema")
    parser.add_argument("--allow-no-question", action="store_true", help="Allow validating Part 2 scripts without '?'")
    parser.add_argument("--fresh", action="store_true", help="Generate a brand-new story via Gemini 4 Hydrogen")
    parser.add_argument("--topic", default="", help="Optional topic hint for Gemini story generation")
    parser.add_argument("--no-mark-used", action="store_true", help="Do not record story_key in used_stories.json")
    args = parser.parse_args()

    if args.validate:
        p = Path(args.validate)
        raw = json.loads(p.read_text(encoding="utf-8"))
        lines = validate_story_lines(raw, require_question=not args.allow_no_question)
        p.write_text(json.dumps(lines, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"VALID: {p} ({len(lines)} lines, {_word_count(lines)} words)")
        return

    p1, p2, meta_p = write_story_bundle(
        story_id=args.story_id,
        mark_used=not args.no_mark_used,
        prefer_fresh=args.fresh,
        topic_hint=args.topic,
    )
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    print(f"Generated 2-Part Bundle: {p1.parent}")
    print(f"  Part 1: {p1.name} ({meta['part_01_lines']} lines, {meta['part_01_word_count']} words)")
    print(f"  Part 2: {p2.name} ({meta['part_02_lines']} lines, {meta['part_02_word_count']} words)")
    print(f"  Total : {meta['total_word_count']} words | {meta['title']}")


if __name__ == "__main__":
    main()

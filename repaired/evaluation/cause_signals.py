"""Conservative lexical cues for a local experiment, never a causal inference."""
import re
import unicodedata

# Avoid assigning the next asset's move to a yield, inventory or demand.
_NEAR = r"(?:(?!금값|금\s*가격|은값|은\s*가격|다우|나스닥|주가|유가|증시|s&p|비트코인|달러|코스피|원유|[;,]).){0,8}"

# A common noun alone is insufficient. Match the direction of a proposed driver.
_TOPICS = {
    "fed_ease": ("통화 완화·인하 기대", r"(?:연준|fed|파월).{0,12}(?:비둘기|완화적)|금리\s*인하(?:에\s*대한)?\s*(?:기대감?|전망|가능성|베팅|시사|확률|관측)"),
    "fed_tight": ("통화 긴축·인하 기대 후퇴", r"(?:매파적?\s*(?:인\s*)?(?:연준|fed|파월)|(?:연준|fed|파월).{0,12}매파)|금리\s*인상(?:\s*(?:우려|가능성|전망|기대))?"),
    "yield_up": ("국채금리 상승", r"국채\s*(?:수익률|금리)" + _NEAR + r"(?:상승|급등|폭등|오름|올라|뛰|껑충|부담|↑)"),
    "yield_down": ("국채금리 하락", r"국채\s*(?:수익률|금리)" + _NEAR + r"(?:하락|내림|급락|떨어|내려|뚝|↓)"),
    "usd_up": ("달러 강세", r"강달러|달러(?:화|가치|지수)?\s*(?:가치|인덱스)?\s*(?:의|가|는)?\s*['‘]?(?:강세|급등|고공행진|상승|반등)"),
    "usd_down": ("달러 약세", r"약달러|달러(?:화|가치|지수)?\s*(?:가치|인덱스)?\s*(?:의|가|는)?\s*['‘]?(?:약세|급락|하락|내림|절하)"),
    "tariff_up": ("관세 부과·무역 갈등", r"관세\s*(?:폭탄|공포|불안|우려|위협|부과|인상|전쟁|갈등|충격|리스크|압박)|무역\s*전쟁"),
    "tariff_down": ("관세 유예·긴장 완화", r"관세.{0,10}(?:유예|철회|완화|인하|면제|합의)|무역\s*(?:휴전|협상\s*타결)"),
    "growth": ("경기 둔화", r"경기\s*(?:둔화|침체|위축|부진)|성장률.{0,6}(?:하향|부진)"),
    "shutdown": ("미 연방정부 셧다운 우려", r"셧다운(?:\s*(?:장기화|위기|우려|공포))?(?!\s*(?:종료|해소|해제))"),
    "oil_up": ("원유 가격 상승", r"(?:국제\s*)?유가\s*(?:가|의|는)?\s*(?:급등|폭등|상승|고공행진)|고유가"),
    "oil_down": ("원유 가격 하락", r"(?:국제\s*)?유가\s*(?:가|의|는)?\s*(?:급락|폭락|하락)"),
    "stockpile_up": ("원유·석유제품 재고 증가", r"(?:원유|석유제품|휘발유|석유)\s*재고" + _NEAR + r"(?:급증|증가|늘어)"),
    "stockpile_down": ("원유·석유제품 재고 감소", r"(?:원유|석유제품|휘발유|석유)\s*재고" + _NEAR + r"(?:급감|감소|줄어)"),
    "supply_up": ("산유국 증산", r"(?:opec\+?|산유국|사우디).{0,16}증산"),
    "supply_down": ("산유국 감산", r"(?:opec\+?|산유국|사우디).{0,16}감산"),
    "shortage": ("공급 부족", r"공급\s*(?:난|부족|차질|우려|감소|위축|불안)"),
    "glut": ("공급 과잉", r"공급\s*(?:과잉|초과|증가)|과잉\s*공급"),
    "demand_up": ("산업·실물 수요 확대", r"(?:산업(?:용)?|실물|원유|석유)\s*수요" + _NEAR + r"(?:증가|확대|급증|늘|회복|강세)"),
    "demand_down": ("실물·원유 수요 둔화", r"(?:산업(?:용)?|실물|원유|석유|중국)\s*수요" + _NEAR + r"(?:감소|둔화|위축|불안|부진)"),
    "jobs_ai": ("AI 고용 충격 우려", r"(?:ai|인공지능).{0,14}고용\s*(?:위협|충격|우려)"),
    "earnings_up": ("기업 실적 호조", r"(?:호|깜짝)\s*실적|실적\s*(?:호조|훈풍|기대|개선|서프라이즈)|어닝\s*서프라이즈"),
    "earnings_down": ("기업 실적 부진", r"실적\s*(?:부진|악화|실망|쇼크|우려)|어닝\s*쇼크"),
    "dip": ("저가 매수", r"(?:저가|반발)\s*매수"),
    "profit": ("차익 실현", r"(?:차익|이익)\s*실현|차익\s*매물"),
    "haven": ("안전자산 선호", r"안전\s*자산\s*(?:에\s*대한\s*)?(?:선호|수요\s*(?:증가|확대)|매수세)"),
}
_REGIONS = {
    "me": ("중동", r"중동|(?<![가-힣])이란|이스라엘|호르무즈|가자지구|레바논|하마스"),
    "ua": ("러시아·우크라이나", r"우크라이나|러시아|러우|러·우"),
}
_ACTIONS = {
    "ease": ("휴전·협상 진전", r"휴전|종전|전쟁을\s*끝낼\s*준비|평화\s*협상|긴장.{0,4}(?:완화|해소)|확전\s*(?:우려|가능성).{0,4}(?:완화|해소)"),
    "risk": ("분쟁 격화·지속", r"충돌|공습|폭격|공격|확전|전쟁(?!을?\s*끝)|봉쇄|분쟁|무력\s*갈등|긴장(?:감)?\s*(?:고조|격화|지속|속|재점화)"),
}
_NEGATED = re.compile(r"^[가은는의을를이]?\s*(?:기대감?|가능성|우려|협상|합의)?[가은는의을를이]?\s*"
                      r"(?:후퇴|약화|사라|낮아|줄|무산|완화|일축|소멸|위반|불발|실패|난항|침해|결렬|깨|불투명|교착|혼선|거부|축소|해소|지연|부인|중단|연기|하락|하지\s*않|아니)")
_CUE = re.compile(
    r"여파|영향|압박|압력|부담|우려|기대|경계|공포|탓|(?<![가-힣])속(?:에|에서)?(?![가-힣])|힘입|따라|때문|배경|자극|견인|끌어|재료|원인|충격|작용|"
    r"호재|악재|소식|훈풍|불안|"
    r"(?:가능성|상승|하락|급락|급등|강세|약세|매수|감소|급감|증가|합의|전망|갈등|긴장|지속|완화|충돌|진전|확대|"
    r"공습|봉쇄|연준|발언|연장|합의안|절하|절상|인상|인하|실망|후퇴|부진|둔화|실현|감산|증산)에(?!도)|"
    r"(?:하|되|오르|내리|그치|커지|잦아들|불거지|확산되|늘어나|늘|줄어들|이어지|높아지|지속되|보이)면서|"
    r"하자|되자|저가\s*매수|매파적|심화|확산|심해|강화|가중|장기화|실망|가운데"
)
_PATTERNS = {key: re.compile(pattern) for key, (_, pattern) in _TOPICS.items()}
NAMES = {key: name for key, (name, _) in _TOPICS.items()}
for region, (name, _) in _REGIONS.items():
    for action, (kind, _) in _ACTIONS.items():
        NAMES[region + "_" + action] = name + " " + kind
_OPPOSITES = [("fed_ease", "fed_tight"), ("glut", "shortage")]
_OPPOSITES += [(key, key[:-3] + "_down") for key in NAMES if key.endswith("_up")]
_OPPOSITES += [(r + "_risk", r + "_ease") for r in _REGIONS]


def signals(ticker, title, summary):
    """Report candidate textual cues only. Do not infer a cause from a price series."""
    out = {}
    text = summary.removeprefix(title).strip()
    for field in (title, text):
        normalized = " ".join(unicodedata.normalize("NFKC", field).split())
        for sentence in re.split(r"(?<!\d)\.(?!\.)|[!?。]", normalized):
            line = sentence.lower()
            if not line:
                continue

            def add(key, match):
                after = line[match.end():match.end()+24]
                if _NEGATED.search(after):
                    if key == "fed_ease":
                        key = "fed_tight"
                    else:
                        return
                start = max(0, match.start() - 14)
                end = min(len(line), match.end() + 26)
                if _CUE.search(line[start:end]) and not re.match(r"\s*(?:에도|와\s*무관)", after):
                    out.setdefault(key, normalized[start:end].strip())

            for key, pattern in _PATTERNS.items():
                if ticker == "XLE" and key in ("oil_up", "oil_down"):
                    continue
                if match := pattern.search(line):
                    add(key, match)
            for region, (_, places) in _REGIONS.items():
                if not re.search(places, line):
                    continue
                for action, (_, words) in _ACTIONS.items():
                    match = re.search(words, line)
                    if match and re.search(places, line[max(0, match.start()-45):match.end()+45]):
                        add(region + "_" + action, match)

    for left, right in _OPPOSITES:
        if left in out and right in out:
            del out[left], out[right]
    return out

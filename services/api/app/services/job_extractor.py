import hashlib
import html
import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "ref", "trk", "gh_src", "lever-source", "fbclid", "gclid", "mc_cid", "mc_eid",
}


def normalize_job_title(title: str) -> str:
    cleaned = re.sub(r"\s+", " ", (title or "").strip())
    cleaned = re.sub(r"\s*[-–|]\s*(remote|hybrid|onsite|us|usa|full[- ]?time).*$", "", cleaned, flags=re.I)
    return cleaned.strip() or title.strip()


def canonicalize_url(raw_url: str | None) -> str | None:
    if not raw_url:
        return None
    parsed = urlparse(raw_url.strip())
    if not parsed.scheme or not parsed.netloc:
        return raw_url.strip()
    filtered_q = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS
    ]
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/") or "/",
            "",
            urlencode(sorted(filtered_q)),
            "",
        )
    )


def clean_job_description_text(raw_text: str) -> str:
    text = html.unescape(raw_text or "")
    text = re.sub(r"<(script|style|nav|footer|header|aside)[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<(br|p|div|li|h[1-6])[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    filtered: list[str] = []
    for ln in lines:
        if not ln:
            if filtered and filtered[-1] != "":
                filtered.append("")
            continue
        if ln.lower() in {
            "apply",
            "apply now",
            "save job",
            "share",
            "report this job",
            "similar jobs",
            "view all jobs",
            "all jobs",
        }:
            continue
        filtered.append(ln)
    return refine_job_description_text("\n".join(filtered).strip())


PAGE_CHROME_MARKERS = (
    "skip to content",
    "skip to site index",
    "cookie consent",
    "manage cookie preferences",
    "strictly necessary cookies",
    "your privacy",
    "upgrade to turbo",
    "apply with autofill",
    "insider connection",
    "why this job is a match",
    "ask orion",
    "customize your resume",
    "similar jobs",
    "related jobs",
    "recommended jobs",
    "facebooklinkedin",
    "copy url",
    "unable to complete this application due to a disability",
    "powered by",
)
TRAILING_CHROME_LINE = re.compile(
    r"^(cookie consent manager|your privacy\b|similar jobs|related jobs|recommended jobs|"
    r"why this job is a match|apply with autofill|upgrade to turbo\b|ask orion|ai tools|"
    r"customize your resume|manage cookie preferences|copyright\b|powered by\b|"
    r"privacy\s*\|?\s*legal|to manage your preferences|#li-[\w-]+|back\s*apply|back$|apply$)\b",
    re.I,
)
LEADING_CHROME_LINE = re.compile(
    r"^(skip to |sign in$|sign up$|back to jobs$|earn up to |jobs$|esc$|early applicant|"
    r"apply with autofill$|report issue$|original job post$|facebook\s*linkedin|copy url$|"
    r"share$|today$|requisition id\b|salary range\b)",
    re.I,
)
DISABILITY_NOTICE = re.compile(r"unable to complete this application due to a disability", re.I)
JD_BODY_START = re.compile(
    r"^(role summary|the role|job description|about the role|responsibilities|"
    r"what you.?ll do|what you bring|requirements|qualifications)\b",
    re.I,
)
NOISE_LINES = {
    "apply",
    "apply now",
    "save job",
    "share",
    "report this job",
    "similar jobs",
    "related jobs",
    "view all jobs",
    "all jobs",
    "sign in",
    "sign up",
    "back to jobs",
    "skip to content",
    "skip to site index",
}


def _is_icon_only_line(line: str) -> bool:
    return bool(line) and len(line) <= 4 and not re.search(r"[A-Za-z0-9]", line)


def _looks_like_jd_body_line(line: str) -> bool:
    text = re.sub(r"\s+", " ", (line or "").strip())
    if not text:
        return False
    return bool(
        len(text) >= 80
        or re.match(r"^[-*•]", text)
        or JD_BODY_START.search(text)
        or re.match(r"^(overview|description)\b", text, re.I)
    )


def _is_portal_header_line(line: str) -> bool:
    text = re.sub(r"\s+", " ", (line or "").strip())
    if not text:
        return True
    if LEADING_CHROME_LINE.search(text) or text.lower() in NOISE_LINES or DISABILITY_NOTICE.search(text):
        return True
    if re.match(r"^(facebook|linkedin|email|x|copy url)$", text, re.I):
        return True
    if re.match(r"^today\s*requisition id\b", text, re.I) or re.match(r"^salary range\b", text, re.I):
        return True
    if re.match(r"^(remote|hybrid|on-?site).{0,40}$", text, re.I) and len(text) <= 40:
        return True
    return len(text) <= 90 and not re.search(r"[.!?]$", text) and not JD_BODY_START.search(text)


def refine_job_description_text(raw: str) -> str:
    lines = (raw or "").splitlines()
    if not lines:
        return ""
    start = next((idx for idx, line in enumerate(lines) if _looks_like_jd_body_line(line)), 0)
    while start > 0:
        prev = lines[start - 1].strip()
        if (
            not prev
            or _is_icon_only_line(prev)
            or LEADING_CHROME_LINE.search(prev)
            or prev.lower() in NOISE_LINES
            or DISABILITY_NOTICE.search(prev)
        ):
            start -= 1
            continue
        if len(prev) <= 90:
            start -= 1
            continue
        break
    body_marker = next((idx for idx, line in enumerate(lines) if JD_BODY_START.search(line.strip())), -1)
    if body_marker > 0:
        leading = lines[:body_marker]
        saw_portal_chrome = any(
            DISABILITY_NOTICE.search(line)
            or LEADING_CHROME_LINE.search(line.strip())
            or re.match(r"^facebook", line.strip(), re.I)
            for line in leading
        )
        if saw_portal_chrome and all(_is_portal_header_line(line) for line in leading):
            start = body_marker
    body = lines[start:]
    end = next(
        (
            idx
            for idx, line in enumerate(body)
            if idx > 0
            and (
                TRAILING_CHROME_LINE.search(line.strip())
                or re.match(r"^when you visit our website, we may store cookies", line.strip(), re.I)
            )
        ),
        -1,
    )
    kept: list[str] = []
    for line in (body[:end] if end >= 0 else body):
        text = line.strip()
        if not text:
            if kept and kept[-1] != "":
                kept.append("")
            continue
        if _is_icon_only_line(text) or LEADING_CHROME_LINE.search(text) or text.lower() in NOISE_LINES:
            continue
        if DISABILITY_NOTICE.search(text) or TRAILING_CHROME_LINE.search(text):
            continue
        if re.match(r"^facebook\s*linkedin", text, re.I) or re.match(r"^#li-[\w-]+$", text, re.I):
            continue
        kept.append(text)
    return "\n".join(kept).strip()


def compute_jd_content_hash(company_name: str, normalized_title: str, cleaned_description: str) -> str:
    canonical_blob = "|".join(
        [
            re.sub(r"\s+", " ", (company_name or "").lower().strip()),
            re.sub(r"\s+", " ", (normalized_title or "").lower().strip()),
            re.sub(r"\s+", " ", (cleaned_description or "").lower().strip()),
        ]
    )
    return hashlib.sha256(canonical_blob.encode("utf-8")).hexdigest()


def detect_platform_from_url(url: str | None) -> str:
    host = (urlparse(url or "").netloc or "").lower()
    if "linkedin.com" in host:
        return "linkedin"
    if "greenhouse.io" in host:
        return "greenhouse"
    if "lever.co" in host:
        return "lever"
    if "ashbyhq.com" in host:
        return "ashby"
    if "myworkdayjobs.com" in host or "workday.com" in host:
        return "workday"
    if "smartrecruiters.com" in host:
        return "smartrecruiters"
    if "indeed.com" in host:
        return "indeed"
    if "icims.com" in host:
        return "icims"
    if "paylocity.com" in host:
        return "paylocity"
    if "jobdiva.com" in host:
        return "jobdiva"
    if "adp.com" in host:
        return "adp"
    return "generic"


ATS_OR_GENERIC_COMPANY_TOKENS = {
    "recruiting", "jobs", "job", "careers", "career", "apply", "www", "boards",
    "board", "talent", "hire", "hiring", "ats", "portal", "candidate", "paylocity",
    "greenhouse", "lever", "ashby", "workday", "myworkdayjobs", "smartrecruiters",
    "icims", "indeed", "linkedin", "jobdiva", "dice", "rippling", "unknown", "company",
    "adp", "workforcenow", "myjobs", "recruitment", "companylogo", "logo",
}
GENERIC_COMPANY_LABELS = {
    "company logo", "career center", "recruitment", "candidate portal", "job posting", "current openings",
}


def _looks_like_recruiting_brand(name: str) -> bool:
    return bool(re.search(r"\b(recruiting|careers|career site|jobs)\b", name or "", flags=re.I))
ROLE_HINT = re.compile(
    r"\b(engineer|developer|manager|director|analyst|scientist|designer|architect|"
    r"specialist|intern|internship|lead|officer|consultant|recruiter|coordinator|"
    r"administrator|programmer|technician)\b",
    re.I,
)


def is_unreliable_company_name(name: str | None) -> bool:
    cleaned = re.sub(r"\s+", " ", (name or "").strip())
    if not cleaned:
        return True
    token = re.sub(r"[^a-z0-9]+", "", cleaned.lower())
    return (
        (not token)
        or token in ATS_OR_GENERIC_COMPANY_TOKENS
        or cleaned.lower() in GENERIC_COMPANY_LABELS
        or bool(re.fullmatch(r"wd\d+", token))
        or _looks_like_recruiting_brand(cleaned)
        or bool(re.search(r"\bcareer center\b", cleaned, flags=re.I))
    )


ABOUT_COMPANY_SKIP = {
    "us", "the role", "the company", "the team", "this role", "this job", "the position",
}


OPENING_COMPANY_SKIP = re.compile(
    r"^(we|our|the|this|you|your|all|client|applicants?|candidates?|employees?)\b",
    re.I,
)
LEGAL_COMPANY_SUFFIX = re.compile(r"\b(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Co\.?)$", re.I)


def company_bare_name(name: str) -> str:
    return re.sub(r",?\s+(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Co\.?)$", "", name or "", flags=re.I).strip()


def company_mentioned_in(name: str, text: str) -> bool:
    bare = company_bare_name(name)
    if not bare:
        return False
    return bool(re.search(rf"\b{re.escape(bare)}\b", text or "", flags=re.I))


def company_from_opening_statement(text: str) -> str:
    lines = [re.sub(r"\s+", " ", line).strip() for line in (text or "").splitlines() if line.strip()][:6]
    for line in lines:
        match = re.match(r"^(.{2,90}?)\s+(?:is|are)\b", line, flags=re.I)
        if not match:
            continue
        candidate = re.sub(r"\s+\([^)]*\)\s*$", "", match.group(1)).strip(" ,")
        if not candidate or len(candidate) > 70 or not re.match(r"^[A-Z0-9]", candidate):
            continue
        if (
            OPENING_COMPANY_SKIP.search(candidate)
            or ROLE_HINT.search(candidate)
            or candidate.lower() in {"summary", "requirements", "qualifications", "responsibilities", "benefits", "overview", "role summary", "job description"}
            or is_unreliable_company_name(candidate)
        ):
            continue
        mentions = len(re.findall(rf"\b{re.escape(company_bare_name(candidate))}\b", text or "", flags=re.I))
        hiring_line = bool(re.search(r"\b(?:is|are)\s+(?:a|an|the|looking|seeking|hiring|currently)\b", line, flags=re.I))
        if LEGAL_COMPANY_SUFFIX.search(candidate) or mentions >= 2 or hiring_line:
            return candidate
    return ""


def company_from_description(text: str) -> str:
    lines = [re.sub(r"\s+", " ", line).strip() for line in (text or "").splitlines() if line.strip()]
    for line in lines:
        match = re.match(r"^about\s+(.{2,60})$", line, flags=re.I)
        if not match:
            continue
        candidate = match.group(1).strip(" :.")
        if not candidate or candidate.lower() in ABOUT_COMPANY_SKIP:
            continue
        if ROLE_HINT.search(candidate) or is_unreliable_company_name(candidate):
            continue
        escaped = re.escape(candidate)
        mentions = len(re.findall(rf"\b{escaped}\b", text or "", flags=re.I))
        if mentions >= 2 or re.search(rf"\b{escaped}\s+is\b", text or "", flags=re.I):
            return candidate
    return company_from_opening_statement(text)


def prefer_description_company(current: str, stated: str, description: str) -> str:
    if not stated or is_unreliable_company_name(stated):
        return current
    if not current or current == "Unknown Company" or is_unreliable_company_name(current):
        return stated
    if not company_mentioned_in(current, description) and company_mentioned_in(stated, description):
        return stated
    if len(stated) > len(current) + 3 and company_mentioned_in(stated, description):
        return stated
    return current


def parse_header_from_description(cleaned: str) -> tuple[str, str]:
    lines = [re.sub(r"\s+", " ", line).strip() for line in (cleaned or "").splitlines() if line.strip()]
    if len(lines) < 2:
        return "", ""
    first, second = lines[0][:120], lines[1][:160]
    if len(first) <= 80 and not ROLE_HINT.search(first) and ROLE_HINT.search(second):
        return first, second
    if ROLE_HINT.search(first) and len(second) <= 80 and not ROLE_HINT.search(second):
        return second, first
    return "", ""


def parse_company_and_title(raw: str) -> tuple[str, str]:
    text = re.sub(r"\s+", " ", (raw or "").strip())
    if not text:
        return "", ""
    at_match = re.match(r"^(.*?)\s+at\s+(.*)$", text, flags=re.I)
    if at_match and ROLE_HINT.search(at_match.group(1)) and not ROLE_HINT.search(at_match.group(2)):
        return at_match.group(2).strip(), at_match.group(1).strip()
    parts = re.split(r"\s+[-|–—]\s+", text)
    if len(parts) >= 2:
        left, right = parts[0].strip(), " - ".join(parts[1:]).strip()
        if ROLE_HINT.search(right) and not ROLE_HINT.search(left):
            return left, right
        if ROLE_HINT.search(left) and not ROLE_HINT.search(right):
            return right, left
    return "", text


def _json_ld_items(parsed: Any) -> list[Any]:
    if isinstance(parsed, list):
        items: list[Any] = []
        for item in parsed:
            items.extend(_json_ld_items(item))
        return items
    if isinstance(parsed, dict) and isinstance(parsed.get("@graph"), list):
        return _json_ld_items(parsed["@graph"])
    return [parsed] if parsed else []


def _is_job_posting_type(type_value: Any) -> bool:
    values = type_value if isinstance(type_value, list) else [type_value]
    return any(re.sub(r"^https?://schema\.org/", "", str(value or ""), flags=re.I) == "JobPosting" for value in values)


MONEY_AMOUNT = r"(?:CA|C|AU|A|US|NZ)?\$\s?\d{1,3}(?:,\d{3})+(?:\.\d{2})?|(?:CA|C|AU|A|US|NZ)?\$\s?\d+(?:\.\d+)?\s*[kK]"
SALARY_RANGE_RE = re.compile(
    rf"(?:{MONEY_AMOUNT})(?:\s*(?:[-–—−]|to)\s*(?:{MONEY_AMOUNT}))?(?:\s*(?:USD|CAD|EUR|GBP))?",
    re.I,
)
SALARY_RANGE_ONLY_RE = re.compile(
    rf"(?:{MONEY_AMOUNT})\s*(?:[-–—−]|to)\s*(?:{MONEY_AMOUNT})(?:\s*(?:USD|CAD|EUR|GBP))?",
    re.I,
)
LABELED_SALARY_RE = re.compile(
    rf"(?:annual base salary(?: range)?|base salary(?: range)?|pay(?: range)?|salary(?: range)?|compensation)[\s\S]{{0,140}}?({SALARY_RANGE_RE.pattern})",
    re.I,
)


def infer_salary(text: str | None) -> str | None:
    value = text or ""
    labeled = LABELED_SALARY_RE.search(value)
    if labeled:
        return re.sub(r"\s+", " ", labeled.group(1)).strip()
    ranged = SALARY_RANGE_ONLY_RE.search(value)
    if ranged:
        return re.sub(r"\s+", " ", ranged.group(0)).strip()
    single = re.search(MONEY_AMOUNT, value, flags=re.I)
    return re.sub(r"\s+", " ", single.group(0)).strip() if single else None


def infer_work_mode(text: str | None) -> str | None:
    value = text or ""
    if re.search(r"\bhybrid\b", value, flags=re.I):
        return "hybrid"
    if re.search(r"\b(?:fully\s+)?remote\b|\btelecommute\b|\bwork from home\b|\bwfh\b", value, flags=re.I) and not re.search(
        r"\bnot remote\b", value, flags=re.I
    ):
        return "remote"
    if re.search(r"\bon-?site\b|\bin[- ]office\b", value, flags=re.I):
        return "onsite"
    return None


ROLE_LOCATION_NOISE = re.compile(
    r"\b(engineer|developer|manager|director|analyst|scientist|designer|architect|specialist|intern|lead|officer|consultant|finance|office of)\b",
    re.I,
)


def looks_like_workplace_line(value: str) -> bool:
    text = (value or "").strip()
    if not text or len(text) > 90:
        return False
    if infer_work_mode(text):
        return True
    if re.match(r"^(?:location|work location|office)\s*[:\-]", text, flags=re.I):
        return True
    if re.match(r"^[A-Za-z .'-]+,\s*[A-Z]{2}(?:\s*,\s*(?:USA|US|United States))?$", text):
        return True
    return bool(re.match(r"^(?:USA|US|United States|Canada|UK|United Kingdom)$", text, flags=re.I))


def workplace_snippet(value: str | None) -> str | None:
    match = re.search(
        r"\b((?:fully\s+)?(?:remote|hybrid|on-?site|onsite)(?:\s*[-–—•|,]\s*|\s*\()?[A-Za-z0-9 .,'()]{0,40})",
        value or "",
        flags=re.I,
    )
    return match.group(1).strip() if match else None


def parse_workplace_location(raw: str | None) -> dict[str, str | None]:
    text = re.sub(r"\s*(?:job\s*)?id#?:?\s*[A-Z0-9._-]+\s*$", "", raw or "", flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return {"work_mode": None, "location": None}
    work_mode = infer_work_mode(text)
    location = text
    location = re.sub(r"\bfully\s+", "", location, flags=re.I)
    location = re.sub(
        r"\b(?:remote|hybrid|on-?site|onsite|in[- ]office|telecommute|work from home|wfh)\b",
        " ",
        location,
        flags=re.I,
    )
    location = re.sub(r"[()]", " ", location)
    location = re.sub(r"\b(?:full[- ]?time|part[- ]?time|contract|internship)\b", " ", location, flags=re.I)
    location = re.sub(r"\s*[-–—•|,/]\s*", ", ", location)
    location = re.sub(r"^[,\s]+|[,\s]+$", "", location)
    location = re.sub(r"\s+", " ", location).strip()
    country = re.search(r"\b(USA|US|United States|Canada|United Kingdom|UK)\b", location or "", flags=re.I)
    city = re.search(r"\b([A-Za-z .'-]+,\s*[A-Z]{2})\b", location or "")
    if city or country:
        location = (city.group(1) if city else None) or (country.group(1) if country else location)
    elif location and (len(location) > 60 or ROLE_LOCATION_NOISE.search(location)):
        location = ""
    if not location and not work_mode and len(text) <= 60 and not ROLE_LOCATION_NOISE.search(text):
        location = text
    if re.fullmatch(r"usa|us", location or "", flags=re.I):
        location = location.upper()
    return {"work_mode": work_mode, "location": location or None}


def resolve_work_environment(*sources: str | None) -> dict[str, str | None]:
    work_mode = None
    location = None
    for source in sources:
        if not source:
            continue
        chunks = [source, workplace_snippet(source), *[part.strip() for part in re.split(r"[\n|]", source) if part.strip()]]
        for chunk in chunks:
            if not chunk:
                continue
            snippet = workplace_snippet(chunk)
            if not looks_like_workplace_line(chunk) and not snippet:
                continue
            parsed = parse_workplace_location(chunk if looks_like_workplace_line(chunk) else snippet)
            if not work_mode and parsed["work_mode"]:
                work_mode = parsed["work_mode"]
            loc = parsed["location"]
            if (
                not location
                and loc
                and (
                    parsed["work_mode"]
                    or re.search(r",\s*[A-Z]{2}\b", loc)
                    or re.search(r"\b(?:USA|United States|Canada|UK|United Kingdom)\b", loc, flags=re.I)
                )
            ):
                location = loc
        if work_mode and location:
            break
    if not work_mode:
        for source in sources:
            mode = infer_work_mode(workplace_snippet(source))
            if mode:
                work_mode = mode
                break
    return {"work_mode": work_mode, "location": location}


def extract_job_from_html_or_text(
    *,
    url: str | None = None,
    raw_html: str | None = None,
    raw_text: str | None = None,
    page_title: str | None = None,
    source_platform: str | None = None,
) -> dict[str, Any]:
    platform = source_platform or detect_platform_from_url(url)
    canonical = canonicalize_url(url)
    method = "manual"
    confidence = 0.65

    company = ""
    title = ""
    location = None
    salary = None
    employment_type = None
    work_mode = None
    ext_job_id = None
    raw_desc = raw_text or ""

    # Tier 1: Inspect JSON-LD JobPosting
    if raw_html:
        for script_match in re.finditer(
            r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            raw_html,
            flags=re.I | re.S,
        ):
            try:
                parsed = json.loads(script_match.group(1).strip())
                items = _json_ld_items(parsed)
                for item in items:
                    if isinstance(item, dict) and _is_job_posting_type(item.get("@type")):
                        title = str(item.get("title") or title)
                        org = item.get("hiringOrganization")
                        if isinstance(org, dict):
                            company = str(org.get("name") or company)
                        elif isinstance(org, str):
                            company = org
                        desc_html = str(item.get("description") or "")
                        if desc_html:
                            raw_desc = desc_html
                        emp = item.get("employmentType")
                        employment_type = emp[0] if isinstance(emp, list) and emp else (str(emp) if emp else None)
                        loc = item.get("jobLocation")
                        if isinstance(loc, dict):
                            addr = loc.get("address", {})
                            if isinstance(addr, dict):
                                location = ", ".join(
                                    str(p) for p in [addr.get("addressLocality"), addr.get("addressRegion")] if p
                                ) or None
                        if item.get("jobLocationType") == "TELECOMMUTE":
                            work_mode = "remote"
                        salary_obj = item.get("baseSalary")
                        if isinstance(salary_obj, dict):
                            salary_val = salary_obj.get("value")
                            if isinstance(salary_val, dict):
                                min_v, max_v = salary_val.get("minValue"), salary_val.get("maxValue")
                                if min_v and max_v:
                                    salary = f"${int(float(min_v)):,} - ${int(float(max_v)):,}"
                                elif salary_val.get("value"):
                                    salary = f"${int(float(salary_val['value'])):,}"
                        ident = item.get("identifier")
                        if isinstance(ident, dict) and ident.get("value"):
                            ext_job_id = str(ident["value"])
                        method = "json_ld"
                        confidence = 0.95
                        break
            except Exception:
                continue

        if not company:
            logo_match = re.search(
                r'id=["\']LayoutLogoName["\'][^>]*>([^<]+)',
                raw_html,
                flags=re.I,
            )
            if logo_match:
                company = html.unescape(logo_match.group(1)).strip()
        if not company or not title:
            page_data_match = re.search(r"window\.pageData\s*=\s*(\{.*?\});", raw_html, flags=re.S)
            if page_data_match:
                try:
                    page_data = json.loads(page_data_match.group(1))
                    if not title:
                        title = str(page_data.get("jobTitle") or title)
                    if not company:
                        company = str(page_data.get("moduleName") or company)
                except Exception:
                    pass
        if not title:
            preview_title = re.search(
                r'class=["\'][^"\']*job-preview-title[^"\']*["\'][^>]*>\s*(?:<span>)?([^<]+)',
                raw_html,
                flags=re.I,
            )
            if preview_title:
                title = html.unescape(preview_title.group(1)).strip()

        if not raw_desc:
            details_match = re.search(
                r'<div class=["\']job-preview-details["\']>(.*)</div>\s*<div class=["\']preview-bottom-apply-btn["\']',
                raw_html,
                flags=re.I | re.S,
            )
            raw_desc = details_match.group(1) if details_match else raw_html
            method = "html_semantic"
            confidence = 0.72

    cleaned = clean_job_description_text(raw_desc)

    parsed_company, parsed_title = parse_company_and_title(page_title or "")
    header_company, header_title = parse_header_from_description(cleaned)
    section_titles = {
        "role summary",
        "the role",
        "job description",
        "responsibilities",
        "requirements",
        "qualifications",
        "about us",
        "overview",
    }
    if (title or "").strip().lower() in section_titles:
        title = ""
    if (parsed_title or "").strip().lower() in section_titles:
        parsed_title = ""
    if not title:
        title = parsed_title
    if header_title and (not title or (title == parsed_title and not ROLE_HINT.search(title or ""))):
        title = header_title
    portal_title = re.search(r"\b(career center|recruitment|candidate portal)\b", title or "", flags=re.I)
    if portal_title or not title:
        raw_lines = [re.sub(r"\s+", " ", line).strip() for line in (raw_text or raw_desc or "").splitlines() if line.strip()]
        marker = next((idx for idx, line in enumerate(raw_lines) if JD_BODY_START.search(line)), -1)
        if marker > 0:
            role_line = next(
                (
                    line
                    for line in reversed(raw_lines[:marker])
                    if ROLE_HINT.search(line) and len(line) <= 120 and not DISABILITY_NOTICE.search(line)
                ),
                "",
            )
            if role_line:
                title = role_line
    if (not company or is_unreliable_company_name(company)) and parsed_company:
        company = parsed_company
    if (not company or is_unreliable_company_name(company)) and header_company:
        company = header_company
    description_company = company_from_description(cleaned)
    if method != "json_ld":
        company = prefer_description_company(company, description_company, cleaned)
    elif (not company or is_unreliable_company_name(company)) and description_company:
        company = description_company
    if company and title:
        escaped_company = re.escape(company)
        title = re.sub(rf"^{escaped_company}\s*[-|–—:]\s*", "", title, flags=re.I).strip() or title

    if not title or title.strip().lower() in section_titles:
        first_line = next(
            (
                line.strip()
                for line in cleaned.splitlines()
                if line.strip() and line.strip().lower() not in section_titles
            ),
            "Software Engineer",
        )
        title = first_line[:120]
    if not company or is_unreliable_company_name(company):
        company = "Unknown Company"

    if not salary:
        salary = infer_salary(cleaned) or infer_salary(raw_desc)
    env = resolve_work_environment(location, page_title, title, cleaned, url)
    if env["location"]:
        location = env["location"]
    if not work_mode:
        work_mode = env["work_mode"]

    norm_title = normalize_job_title(title)
    content_hash = compute_jd_content_hash(company, norm_title, cleaned)

    return {
        "company_name": company,
        "original_title": title,
        "normalized_title": norm_title,
        "location": location,
        "salary_range": salary,
        "employment_type": employment_type,
        "work_mode": work_mode,
        "source_platform": platform,
        "original_url": url,
        "canonical_url": canonical,
        "external_job_id": ext_job_id,
        "raw_description": raw_desc,
        "cleaned_description": cleaned,
        "extraction_method": method,
        "extraction_confidence": confidence,
        "content_hash": content_hash,
    }

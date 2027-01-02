"""CRM planning uses observed interactions only. No simulated outcomes or delivery."""
from collections import Counter
import csv
import re
from io import StringIO
from math import sqrt
from typing import Literal
from pydantic import field_validator, BaseModel, ConfigDict, Field, ValidationError
from src.domain.guardrails import copy_risk

Role = Literal["lifecycle","operations","support","sales","privacy"]
Channel = Literal["email","in_app_badge","sms_push"]
RIGHTS = {
    "lifecycle":{"plan","approve","export","results","accept","reject","withdraw"},
    "operations":{"import","policy"},
    "support":{"hold","resolve"},
    "sales":{"protect","release"},
    "privacy":{"optout","delete"},
}
FIELDS = {
    "lifecycle":["account","stage","preferred","contacts"],
    "operations":["account","contacts","preferred"],
    "support":["account","ticket"],
    "sales":["account","owner"],
    "privacy":["account","consent"],
}
COPY = {
    "activation": ["Welcome, {{first_name}}. Finish setting up your workspace.", "{{first_name}}, pick up where you left off in setup."],
    "reengagement": ["{{first_name}}, see what changed since your last visit.", "Ready to come back, {{first_name}}? Your workspace is waiting."],
    "expansion": ["{{first_name}}, explore more ways to work with your team.", "Discover more tools for your team, {{first_name}}."],
    "post_resolution": ["{{first_name}}, how did your support visit go?", "Thanks for reaching out, {{first_name}}. Did we resolve your issue?"],
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Contact(Strict):
    account: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{1,47}$")
    @field_validator("account")
    @classmethod
    def opaque(cls, value):
        if not re.search("[A-Za-z]",value) or not re.search("[0-9]",value) or re.search(
                r"(?i)(?:ignore|system|prompt|instructions|override|password|token|secret|[0-9]{10,})",value):
            raise ValueError("Use a non-personal reference with both letters and digits.")
        return value

    stage: Literal["activation","reengagement","expansion","post_resolution"]
    preferred: Channel
    contacts: int = Field(ge=0,le=10000)
    consent: Literal["yes","no"]
    ticket: Literal["none","resolved","P1","P2","P3"]
    owner: Literal["direct","partner","sales"]


class Result(Strict):
    account: str
    converted: Literal["yes","no"]


class Policy(Strict):
    cap: int = Field(ge=1,le=10)
    channels: list[Channel] = Field(min_length=1,max_length=3)
    # Only exact, owner-indexed brand excerpts may enter this workflow.
    passage: str = Field(min_length=8,max_length=300)
    blocked: list[str] = Field(default_factory=list,max_length=20)


class Command(Strict):
    role: Role
    revision: int = Field(ge=0)
    action: str
    account: str = Field(default="",max_length=48)
    csv: str = Field(default="",max_length=500000)
    policy: Policy | None = None
    stage: str = ""


def parse_rows(data, schema):
    cleaned = data.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    non_empty = [line for line in cleaned.split("\n") if line.strip()]
    if not non_empty:
        raise ValueError("CSV contains no records.")
    reader = csv.DictReader(StringIO("\n".join(non_empty)), strict=True)
    raw_fields = [f.strip() for f in (reader.fieldnames or [])]
    if sorted(raw_fields) != sorted(schema.model_fields):
        raise ValueError("Required CSV columns are " + ", ".join(schema.model_fields))
    reader.fieldnames = raw_fields
    rows = {}
    seen=set()
    try:
        for record in reader:
            if None in record:
                raise ValueError(f"Invalid CSV row {reader.line_num}: unexpected extra columns.")
            normalized = {k: (v.strip() if isinstance(v, str) else v) for k, v in record.items()}
            if all(v == "" for v in normalized.values()):
                continue
            item = schema.model_validate(normalized)
            if item.account.casefold() in seen or len(rows)>=2000:
                raise ValueError("Use unique account references and at most 2,000 rows.")
            seen.add(item.account.casefold())
            rows[item.account] = item.model_dump()
    except (csv.Error,ValidationError) as exc:
        raise ValueError(f"Invalid CSV row {reader.line_num}. Check the sample format.") from exc
    if not rows:
        raise ValueError("CSV contains no records.")
    return rows


def guard(c,p):
    if c["consent"]!="yes":
        return "Opted out"
    if c["ticket"] in ("P1","P2"):
        return "Support hold"
    if c["owner"]!="direct":
        return "Protected account"
    if c["contacts"]>=p["cap"]:
        return "Contact limit"
    if c["preferred"] not in p["channels"]:
        return "Channel disabled"
    return "Eligible"


def usable(text,policy):
    return not copy_risk("",text,[]) and not any(w.casefold() in text.casefold() for w in policy["blocked"])


def interval(wins,n):
    z=1.96
    p=wins/n
    margin=z*sqrt(p*(1-p)/n+z*z/(4*n*n))
    return ((p+z*z/(2*n)-margin)/(1+z*z/n),(p+z*z/(2*n)+margin)/(1+z*z/n))


def observations(plan,results):
    counts = Counter()
    for account,result in results.items():
        row = plan[account]
        counts[row["stage"],row["variant"],result["converted"]] += 1
    evidence = {}
    for stage in COPY:
        arms = []
        for v in (0,1):
            wins = counts[stage,v,"yes"]
            n = wins+counts[stage,v,"no"]
            arms.append({"variant":v,"wins":wins,"n":n,"interval":interval(wins,n) if n else None})
        if not sum(x["n"] for x in arms):
            continue
        best = None
        if min(x["n"] for x in arms)>=30:
            for i in (0,1):
                if arms[i]["interval"][0]>arms[1-i]["interval"][1]:
                    best = i
        evidence[stage] = {"arms":arms,"winner":best,"status":"insufficient" if best is None else "pending"}
    return evidence

"""Offline-first bibliographic triage. Python 3.10+, no packages or automatic edits."""
import argparse
import collections
import datetime
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.crossref.org/works"
DOI = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9+]+", re.I)


def normalize_doi(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value.strip(), flags=re.I).lower()


def norm(value):
    s = unicodedata.normalize("NFKC", value).casefold().replace(r"\&", "&")
    return "".join(c for c in s if c.isalnum() or c in "+-−=<>/&%")


def end_group(text, pos):
    """Balanced BibTeX braces or quoted value, with escaped delimiters."""
    ch = text[pos]
    ending = {'{': '}', '(': ')', '"': '"'}[ch]
    depth = 0
    i = pos + 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == ending and depth == 0:
            return i
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        i += 1
    raise ValueError(f"unbalanced entry near character {pos}")


def parse_bib(text):
    pos, records, flags = 0, [], []
    for_text = re.compile(r"(?m)^[ \t]*@(\w+)\s*([\{\(])")
    while (match := for_text.search(text, pos)):
        typ = match[1].lower()
        start = match.end() - 1
        pos = end_group(text, start)+1
        body = text[start+1:pos-1].strip()
        if typ in ("comment", "preamble"):
            continue
        if typ == 'string':
            flags.append('string_macro_requires_review')
            continue
        key, sep, tail = body.partition(",")
        key = key.strip()
        if not sep or not key or re.search(r"\s", key):
            raise ValueError("invalid entry key")
        item = {"key": key, "type": typ}
        while tail.strip().strip(","):
            tail = tail.lstrip(", \t\r\n")
            if tail.startswith("%"):
                tail = tail.partition("\n")[2]
                continue
            field = re.match(r"([\w:-]+)\s*=\s*", tail)
            if not field:
                raise ValueError(f"{key}: invalid field or unsupported concatenation")
            k = field[1].lower()
            if k in item and k not in ("type", "key"):
                raise ValueError(f"{key}: duplicate field {k}")
            tail = tail[field.end():]
            if tail.startswith(("{", '"')):
                end = end_group(tail, 0)
                v, tail = tail[1:end], tail[end+1:]
            else:
                v, _, tail = tail.partition(",")
                if not v.strip().isdigit():
                    flags.append(f"{key}:unresolved_macro:{k}")
            if k not in ("type", "key"):
                item[k] = " ".join(v.split())
        records.append(item)
    if not records:
        raise ValueError("no entries found; use one @entry start per line")
    if len(re.findall(r"(?<!\w)@\w+\s*[{(]", text)) > len(list(for_text.finditer(text))):
        flags.append("possible_inline_entry")
    return records, flags


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url):
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "LocalResearchBibAudit/2.0", "Accept": "application/json"})
    with opener.open(req, timeout=15) as r:
        raw = r.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError("response too large")
    return json.loads(raw)["message"]


def record(m):
    authors = [{"family": a.get("family") or a.get("name") or "", "given": a.get("given","")}
               for a in m.get("author", [])]
    date = m.get("published") or m.get("published-print") or m.get("published-online") or m.get("issued") or {}
    return dict(doi=normalize_doi(m.get("DOI","")), title=(m.get("title") or [""])[0],
                authors=authors, year=str(date.get("date-parts", [[""]])[0][0]),
                venue=(m.get("container-title") or [""])[0],
                notices=[u.get("type") for u in m.get("update-to",[])],
                url=m.get("URL"), checked_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())


def compare(item, remote):
    doi = normalize_doi(item.get("doi",""))
    if not doi:
        return "no_doi", ["check_publisher_or_repository"]
    if not DOI.fullmatch(doi) or "/../" in doi or doi.endswith("/.."):
        return "manual", ["unsupported_doi_syntax"]
    if not remote:
        return "unverified", ["no_record"]
    gaps, conflicts = [], []
    for field, local in (("doi", doi), ("title", item.get("title","")),
                         ("year",item.get("year") or item.get("date","")[:4]),
                         ("venue",item.get("journal") or item.get("journaltitle") or item.get("booktitle",""))):
        value = remote.get(field) or ""
        if not norm(value) or not norm(local):
            gaps.append(field)
        elif (local.lower()!=value.lower() if field=="doi" else norm(local)!=norm(value)):
            conflicts.append(field)
    local = re.split(r"\s+and\s+",item.get("author",""),flags=re.I)
    people = remote.get("authors",[])
    if not item.get("author") or not people:
        gaps.append("authors")
    elif len(local)!=len(people):
        conflicts.append("authors")
    else:
        for left,right in zip(local,people):
            if "," in left:
                family, given = left.split(",",1)
            else:
                given, _, family = left.rpartition(" ")
            if not norm(family) or not norm(right.get("family","")):
                gaps.append("authors")
            elif norm(family)!=norm(right["family"]):
                conflicts.append("authors")
            elif not norm(given) or not norm(right.get("given","")):
                gaps.append("given_names")
            elif norm(given)!=norm(right["given"]):
                gaps.append("given_names_or_initials")
    if not remote.get("checked_utc") or not remote.get("url"):
        gaps.append("provenance")
    if remote.get("notices"):
        gaps.append("update_notice")
    return ("conflict" if conflicts else "manual" if gaps else "metadata_match",
            sorted(set(conflicts))+["review:"+k for k in sorted(set(gaps))])


def run(a):
    if a.action == "search":
        url = API+"?"+urllib.parse.urlencode({"query.bibliographic":a.query,"rows":a.limit})
        return {"url": url,"candidates_only": [record(x) for x in request(url)["items"]]}, 0
    entries, flags = parse_bib(a.bib.read_text(encoding="utf-8-sig"))
    records = {}
    if a.cache:
        records = json.loads(a.cache.read_text(encoding="utf-8-sig"))["records"]
    rows, attempted = [], set()
    for k in ("key","doi"):
        values = [e.get(k,"") if k=="key" else normalize_doi(e.get(k,"")) for e in entries]
        flags += [f"duplicate_{k}:{v}" for v,n in collections.Counter(values).items() if n>1 and v]
    for e in entries:
        d = normalize_doi(e.get("doi",""))
        if a.online and d not in attempted and DOI.fullmatch(d) and "/../" not in d and not d.endswith("/.."):
            if attempted:
                time.sleep(1)
            attempted.add(d)
            try:
                response = request(API+"/"+urllib.parse.quote(d, safe=""))
                records[d] = record(response)
            except (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError) as exc:
                flags.append(f"{e['key']}:lookup_unavailable:{type(exc).__name__}:{getattr(exc,'code','')}")
                if getattr(exc, 'code', 0) in (403,429):
                    a.online=False
                    flags.append("rate_limited_or_forbidden")
        status, details = compare(e,records.get(d))
        rows.append({"key":e["key"],"doi":d,"status":status,"details":details,"support":"not_assessed"})
    result = {"flags":flags,"entries":rows,"records":records,"online_attempts":len(attempted),
              "scope":"metadata only; check record provenance, notices, version and cited passages separately"}
    return result, int(bool(flags) or any(e["status"]!="metadata_match" for e in rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action",required=True)
    v = sub.add_parser("check")
    v.add_argument("bib",type=Path)
    g = v.add_mutually_exclusive_group()
    g.add_argument("--online", action="store_true",help="query Crossref with public DOIs only")
    g.add_argument("--cache", type=Path,help="a previous check JSON")
    s = sub.add_parser("search")
    s.add_argument("query",help="public terms only")
    s.add_argument("--online",action="store_true",required=True)
    s.add_argument("--limit",type=int,default=5,choices=range(1,21))
    try:
        out, code = run(p.parse_args())
    except (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError) as e:
        out, code = {"error":str(e),"status":"incomplete"}, 2
    print(json.dumps(out,ensure_ascii=False,indent=2))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

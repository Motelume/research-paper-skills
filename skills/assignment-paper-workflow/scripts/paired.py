"""Descriptive paired summaries, matching independent units by key, never by row order."""
import argparse
import csv
import hashlib
import io
import json
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
import sys


def table(path,key,field):
    data=path.read_bytes()
    reader=csv.DictReader(io.StringIO(data.decode("utf-8-sig"),newline=""))
    cols=reader.fieldnames or []
    if len(set(cols))!=len(cols) or not {key,field}.issubset(cols) or key==field:
        raise ValueError("missing, duplicated, or ambiguous columns")
    values={}
    for row in reader:
        k=(row[key] or "").strip()
        if not k or k in values or None in row:
            raise ValueError(f"invalid or repeated key at row {reader.line_num}")
        v=Decimal(row[field] or "")
        if not v.is_finite() or abs(v.adjusted())>100:
            raise ValueError("expected finite values")
        values[k]=v
    if not values:
        raise ValueError("empty input")
    return values,{"file":path.name,"sha256":hashlib.sha256(data).hexdigest(),"field":field}


def run(a):
    x,src=table(a.baseline,a.key,a.x)
    y,alt=table(a.variant,a.key,a.y)
    if x.keys()!=y.keys():
        raise ValueError("pair sets differ; no silent row dropping")
    with localcontext() as ctx:
        ctx.prec=34
        n=len(x)
        d=[y[k]-x[k] for k in sorted(x)]
        mean_x=sum(x.values())/n
        mean_y=sum(y.values())/n
        delta=sum(d)/n
        return dict(kind=a.kind,unit=a.unit,key=a.key,baseline=src,variant=alt,n=n,
                    mean_baseline=str(mean_x),mean_variant=str(mean_y),
                    delta_variant_minus_baseline=str(delta),
                    relative_change_pct=str(100*delta/mean_x) if mean_x>0 and min(x.values())>=0 and min(y.values())>=0 else None,
                    lower=sum(z<0 for z in d),equal=d.count(0),higher=sum(z>0 for z in d),
                    min_delta=str(min(d)),max_delta=str(max(d)),scope="equal weights per key; descriptive only; relative change uses baseline mean")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("variant",type=Path)
    for name in ("key","x","y","unit"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--kind",choices=["synthetic","simulation","hardware","observational"],required=True)
    try:
        print(json.dumps(run(p.parse_args()),ensure_ascii=False,indent=2))
    except (OSError,ValueError,InvalidOperation,csv.Error) as e:
        print(json.dumps({"error":str(e)},ensure_ascii=False))
        return 2
    return 0


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

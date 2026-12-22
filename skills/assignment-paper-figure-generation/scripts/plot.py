"""Export literal numeric CSV series as a new candidate. Python 3.10+, Matplotlib."""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import warnings


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load(a,raw):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    cols=reader.fieldnames or []
    fields=[a.x,*a.y]
    if len(set(cols))!=len(cols) or len(fields)!=len(set(fields)) or not set(fields)<=set(cols):
        raise ValueError("missing or duplicate columns")
    result={k:[] for k in fields}
    for row in reader:
        if None in row:
            raise ValueError("ragged row")
        for k in fields:
            val=float(row[k] or "")
            if not math.isfinite(val):
                raise ValueError(f"nonfinite {k} on row {reader.line_num}")
            result[k].append(val)
    x=result[a.x]
    if not x or (len(x)<2 and a.mode=="line"):
        raise ValueError("insufficient rows")
    if a.mode=="line" and any(i>=j for i,j in zip(x,x[1:])):
        raise ValueError("line mode requires strictly increasing x; inspect order")
    if a.mode=="paired" and (len(a.y)!=2 or len(set(x))!=len(x)):
        raise ValueError("paired mode requires two series and unique numeric keys")
    return result


def run(a):
    if not 55<=a.width_mm<=300 or not 1<=len(a.y)<=4:
        raise ValueError("use 55-300 mm and 1-4 series or use a custom layout")
    names=a.labels or a.y
    if len(names)!=len(a.y) or len(set(names))!=len(names) or not all(s.strip() for s in names):
        raise ValueError("provide one distinct label per series")
    raw=a.csv.read_bytes()
    data=load(a,raw)
    import matplotlib as mpl
    mpl.use("Agg")
    from matplotlib import pyplot as plt
    warnings.filterwarnings("error",message=".*[Gg]lyph.*missing.*")
    warnings.filterwarnings("error",message=".*constrained_layout.*")
    mpl.rcdefaults()
    mpl.rcParams.update({"text.usetex":False,"font.size":8.5,"axes.labelsize":9,
                         "pdf.fonttype":42,"font.family":a.font,"legend.fontsize":8,
                         "axes.spines.top":False,"axes.spines.right":False,
                         "svg.hashsalt":"research-plot","savefig.bbox":None})
    from matplotlib.font_manager import findfont,FontProperties
    findfont(FontProperties(family=[a.font]),fallback_to_default=False)
    width=a.width_mm/25.4
    x=data[a.x]
    styles=[("#165080","o","-"),("#B74716","s","--"),("#067966","^","-."),("#79488C","D",":")]
    fig,ax=plt.subplots(figsize=(width,max(2.35,width*.72)),layout="constrained")
    ax.set_axisbelow(True)
    ax.grid(axis="y",color="#D4D9DE",lw=.55)
    if a.mode=="paired":
        ax.vlines(x,data[a.y[0]],data[a.y[1]],color="#6B7480",linewidth=1.1)
        if len(x)<=12:
            ax.set_xticks(sorted(x))
    # Overplotting equal observations can hide a series. Keep coordinates exact.
    counts=Counter((u,v) for field in a.y for u,v in zip(x,data[field]))
    shared=sum(n>1 for n in counts.values())
    for i,(field,label) in enumerate(zip(a.y,names)):
        col,m,ls=styles[i]
        ring=bool(shared and i%2)
        face="none" if ring else ("white" if i%2 else col)
        ax.plot(x,data[field],label=label,color=col,marker=m,markersize=7.5 if ring else 4.6,
                markerfacecolor=face,markeredgewidth=1.1,
                linewidth=1.25,linestyle=ls if a.mode=="line" else "none")
    ax.set_xlabel(a.xlabel)
    ax.set_ylabel(a.ylabel)
    ax.margins(x=.09,y=.12)
    legend=ax.legend(loc="lower center",bbox_to_anchor=(.5,1.01),frameon=False,
                     ncol=min(2,len(names)),borderaxespad=0,handletextpad=.45,columnspacing=1.1)
    if a.kind in ("synthetic","simulation"):
        fig.suptitle("SYNTHETIC DATA" if a.kind=="synthetic" else "SIMULATION",
                     fontsize=7.5,weight="bold",color="#424D5C")
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    elements=[legend,ax.xaxis.label,ax.yaxis.label]
    for axis,limits,dimension in ((ax.xaxis,ax.get_xlim(),0),(ax.yaxis,ax.get_ylim(),1)):
        ticks=[label for label in axis.get_ticklabels() if label.get_visible() and
               label.get_text() and limits[0]<=label.get_position()[dimension]<=limits[1]]
        elements.extend(ticks)
        elements.append(axis.get_offset_text())
        boxes=[label.get_window_extent(renderer) for label in ticks]
        if any(u.overlaps(v) for u,v in zip(boxes,boxes[1:])):
            raise ValueError("tick labels overlap; increase width or use a custom layout")
    for element in elements:
        if not element.get_visible():
            continue
        box=element.get_window_extent(renderer)
        if box.x0<-.5 or box.y0<-.5 or box.x1>fig.bbox.x1+.5 or box.y1>fig.bbox.y1+.5:
            raise ValueError("possible clipping; shorten text or increase width")
    out=a.out
    out.mkdir(parents=True,exist_ok=False)
    fig.savefig(out/"figure.pdf",metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(out/"preview.png",dpi=300)
    from PIL import Image
    with Image.open(out/"preview.png") as im:
        im.convert("L").save(out/"gray.png")
    plt.close(fig)
    meta={"status":"candidate; verify data, caption, final size and gray preview",
          "source":a.csv.name,"input_sha256":digest(raw),"script_sha256":digest(Path(__file__).read_bytes()),
          "python":sys.version.split()[0],"matplotlib":mpl.__version__,
          "settings":{k:v for k,v in vars(a).items() if k not in ("csv","out")},
          "coincident_locations":shared,
          "review":["Coincident points: inspect all series and explain ties in caption."] if shared else [],
          "rows":len(x),"range":{k:[min(v),max(v)] for k,v in data.items()},
          "transform":"none","pdf_sha256":digest((out/"figure.pdf").read_bytes())}
    (out/"manifest.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return meta


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv",type=Path)
    p.add_argument("--out",type=Path,required=True,help="new directory")
    p.add_argument("--kind",choices=("synthetic","simulation","hardware","observational"),required=True)
    p.add_argument("--mode",choices=("line","points","paired"),required=True)
    p.add_argument("--x",required=True)
    p.add_argument("--y",nargs="+",required=True)
    p.add_argument("--labels",nargs="+")
    p.add_argument("--xlabel",required=True)
    p.add_argument("--ylabel",required=True)
    p.add_argument("--font",default="DejaVu Sans")
    p.add_argument("--width-mm",type=float,required=True)
    try:
        print(json.dumps(run(p.parse_args()),ensure_ascii=False,indent=2))
        return 0
    except (OSError,RuntimeError,ValueError,ImportError,Warning,csv.Error) as e:
        print(json.dumps({"error":str(e),"status":"not approved"},ensure_ascii=False))
        return 2


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

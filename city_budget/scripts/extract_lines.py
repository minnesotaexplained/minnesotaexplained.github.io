"""Step 1: turn every PDF page into positioned text lines (cached as JSON).

Each line: {page, top, x0, x1, size, bold, font, text, words:[{x0,x1,text}]}
"""
import json, sys
import pdfplumber

def page_lines(page):
    words = page.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False)
    words.sort(key=lambda w: (round(w["top"]), w["x0"]))
    lines = []
    for w in words:
        # same line if same font size class and tops within 2pt
        for ln in reversed(lines[-6:]):
            if abs(ln["top"] - w["top"]) <= 2.0 and abs(ln["size"] - w["size"]) < 0.5:
                ln["words"].append(w)
                break
        else:
            lines.append({"top": w["top"], "size": w["size"], "font": w["fontname"], "words": [w]})
    out = []
    for ln in lines:
        ws = sorted(ln["words"], key=lambda w: w["x0"])
        out.append({
            "top": round(ln["top"], 1),
            "x0": round(ws[0]["x0"], 1),
            "x1": round(ws[-1]["x1"], 1),
            "size": round(ln["size"], 1),
            "font": ln["font"].split("+")[-1],
            "text": " ".join(w["text"] for w in ws),
            "words": [{"x0": round(w["x0"], 1), "x1": round(w["x1"], 1), "text": w["text"]} for w in ws],
        })
    out.sort(key=lambda l: (l["top"], l["x0"]))
    return out

def main(pdf_path, out_path):
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, p in enumerate(pdf.pages, 1):
            pages.append({"page": i, "lines": page_lines(p)})
            if i % 50 == 0:
                print(f"  page {i}", file=sys.stderr)
    with open(out_path, "w") as f:
        json.dump(pages, f)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

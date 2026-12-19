import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.analysis import analyze_code
from app.ai_provider import _guess_concepts

samples_dir = Path(__file__).parent / "samples"
files = sorted([f for f in os.listdir(samples_dir) if f.endswith((".py", ".js"))])

print(f"{'Sample File':<25} | {'Intended Bug / Finding':<45} | {'Detected Concepts'}")
print("-" * 95)

results = []
for f in files:
    path = samples_dir / f
    code = path.read_text(encoding="utf-8")
    lang = "javascript" if f.endswith(".js") else "python"
    analysis = analyze_code(code, lang)
    findings = analysis.findings
    findings_str = "; ".join([f.message for f in findings]) if findings else "No findings"
    concepts = _guess_concepts("", findings_str)
    bug_found = len(findings) > 0
    results.append({
        "sample": f,
        "bug_found": bug_found,
        "findings": findings_str,
        "concepts": concepts,
    })
    print(f"{f:<25} | {findings_str[:43]:<45} | {', '.join(concepts)}")

passed = sum(1 for r in results if r["bug_found"] and len(r["concepts"]) > 0)
print("-" * 95)
print(f"Total samples: {len(results)} | Correctly Identified & Tagged: {passed}/{len(results)} ({passed/len(results)*100:.1f}%)")


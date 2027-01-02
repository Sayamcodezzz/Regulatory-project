"""Exercise a disposable Compose stack through Vite. Writes reviews and one test decision."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

import fitz
import httpx

from original_cases import verify_cases
from compose_smoke import smoke_pdf

# Public test inputs only. Reject substitutions, including revised editions.
FILES = {
    "csr-a.pdf": ("https://cdn.pfizer.com/pfizercom/clinical%20trials/csr%20synopsis/C3601002%20Public%20Disclosure%20Synopsis%20.pdf",
                  "07708fde581ad9a51f31f642ab6bb883d0c5f2aed9214ebed4078f9d82d321b5"),
    "csr-b.pdf": ("https://www.clinicaltrialsregister.eu/ctr-search/rest/download/result/attachment/2007-003070-26/1/10511",
                  "6f4012c71d15591de699468803c378d34a8596d38c9e5079ebdb08118e64318c"),
    "label.pdf": ("https://www.accessdata.fda.gov/drugsatfda_docs/label/2025/217906Orig1s000lbl.pdf",
                  "36f1e7ae8af7bf7a07a9f063b567b5d307d194fc14ef9ba217cd39e3fc6aeb06"),
    "letter.pdf": ("https://www.accessdata.fda.gov/drugsatfda_docs/appletter/2025/217906Orig1s000ltr.pdf",
                   "beffa262a7af9fda6b707a5a8d0652f5e7e943f089486b91d5aed9712e1ad49f"),
}


def load(name, folder):
    url, digest = FILES[name]
    if folder:
        raw = (folder / name).read_bytes()
    else:
        urls = [url]
        if "www.accessdata.fda.gov/" in url:
            urls.extend([url + "?download=1", url + "?download=true"])
        for candidate in urls:
            print("Fetching", name, candidate)
            result = subprocess.run([
                "curl", "-fsSL", "--retry", "2", "--max-time", "60",
                "--user-agent", "RegulaCheck/1.0 (+https://github.com/Sayamcodezzz/Regulatory-project)",
                candidate], stdout=subprocess.PIPE)
            if result.returncode == 0 and result.stdout.startswith(b"%PDF-"):
                raw = result.stdout
                break
        else:
            raise RuntimeError(f"Could not download {name}")
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {name}")
    print("Verified", name, digest)
    return raw


def exercise(client, folder, *, allow_smoke=False):
    admin = {"X-Admin-Token": os.environ["ADMIN_API_TOKEN"]}
    from concurrent.futures import ThreadPoolExecutor
    files, generated = {}, set()
    with ThreadPoolExecutor(max_workers=4) as pool:
        requests = {name: pool.submit(load, name, folder) for name in FILES}
        for name, request in requests.items():
            try:
                files[name] = request.result()
            except RuntimeError:
                if not allow_smoke or folder or name not in {"label.pdf", "letter.pdf"}:
                    raise
                print(f"::warning::FDA host unavailable for {name}. Running generated smoke test only.")
                files[name] = smoke_pdf(name)
                generated.add(name)
    counts = lambda: client.get("/api/dashboard").raise_for_status().json()
    before = counts()
    decisions = []

    def review(name, kind, **options):
        print("Reviewing", name, options.get("selected_section", ""))
        result = client.post("/api/reviews", data={"document_type": kind, **options},
                             files={"file": (name, files[name], "application/pdf")}).raise_for_status().json()
        path = "/api/reviews/" + result["id"]
        findings = result["findings"]
        with fitz.open(stream=files[name], filetype="pdf") as source:
            assert result["page_count"] == len(source)
        assert client.get(path + "/report.pdf").status_code == 403
        pdf = client.get(path + "/report.pdf", headers={"X-Report-Token": result["report_token"]})
        with fitz.open(stream=pdf.raise_for_status().content, filetype="pdf") as report:
            text = " ".join(" ".join(p.get_text() for p in report).split())
            assert all(f["rule_id"] in text for f in findings)
            if kind == "ADMINISTRATIVE_DOCUMENT":
                assert "nonbinding" in text and result["guideline_status"] == "REFERENCE_TEMPLATE_ONLY"
        for f in findings:
            if f.get("validation") == "EVENT_INTENSITY_CONFLICT":
                decisions.append((path, f["rule_id"]))
        return findings

    verify_cases(review, generated=generated)
    after = counts()
    for key, delta in dict(documents=20, scientific=2, evidence=2, total=4, pending=4).items():
        assert after[key] - before[key] == delta, (key, before[key], after[key])
    [(path, rule)] = decisions
    client.post(f"{path}/findings/{rule}/decisions", headers=admin,
                json={"decision": "ACKNOWLEDGED", "note": "Compose regression test"}).raise_for_status()
    saved = client.get(path, headers=admin).raise_for_status().json()
    assert next(f for f in saved["findings"] if f["rule_id"] == rule)["history"][-1]["decision"] == "ACKNOWLEDGED"
    updated = counts()
    assert updated["pending"] == after["pending"] - 1 and updated["total"] == after["total"]
    print("Generated smoke inputs:", sorted(generated))
    print("PASS: 20 reviews and exports, 44 document targets, 35 citation pages, "
          "2 known conflicts, reference layout, risk counts and reviewer decision")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with httpx.Client(trust_env=False, base_url="http://127.0.0.1:5173", timeout=180) as client:
        smoke = sys.argv[1:] == ["--allow-smoke"]
        folder = Path(sys.argv[1]) if len(sys.argv) > 1 and not smoke else None
        exercise(client, folder, allow_smoke=smoke)

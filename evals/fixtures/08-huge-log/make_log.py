"""Generate run-9876543280.log (~30 MB) next to this file. Run once before the eval."""
import os

here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, "run-9876543280.log")
J, S = "e2e", "Run npx playwright test"


def line(i, t):
    return f"{J}\t{S}\t2026-12-09T10:{(i // 60) % 60:02d}:{i % 60:02d}.0000000Z {t}\n"


with open(out, "w", encoding="utf-8", newline="") as f:
    i = 0
    f.write(line(i, "##[group]Run npx playwright test"))
    i += 1
    while f.tell() < 15_000_000:
        f.write(line(i, f"[chromium] \u203a checkout.spec.ts:{i % 900}:3 \u203a step {i} ok  GET /api/items?page={i % 40} 200 in {i % 97}ms"))
        i += 1
    for t in ["  1) [chromium] \u203a cart.spec.ts:44:5 \u203a cart \u203a shows coupon total",
              "    Error: expect(received).toHaveText(expected)",
              '    Expected string: "Total: $90.00"',
              '    Received string: "Total: $100.00"',
              "      at /home/runner/work/shop/shop/e2e/cart.spec.ts:51:38"]:
        f.write(line(i, t))
        i += 1
    while f.tell() < 30_000_000:
        f.write(line(i, f"[chromium] \u203a search.spec.ts:{i % 700}:3 \u203a step {i} ok  GET /api/search?q=item{i % 50} 200 in {i % 89}ms"))
        i += 1
    for t in ["  1 failed", "    [chromium] \u203a cart.spec.ts:44:5 \u203a cart \u203a shows coupon total",
              "  311 passed (14.2m)", "##[error]Process completed with exit code 1."]:
        f.write(line(i, t))
        i += 1
print(out, os.path.getsize(out))

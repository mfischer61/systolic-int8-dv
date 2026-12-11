"""Exit non-zero if a cocotb results.xml has any failure (for make/CI)."""

import sys
import xml.etree.ElementTree as ET

path = sys.argv[1] if len(sys.argv) > 1 else "results.xml"
root = ET.parse(path).getroot()
cases = list(root.iter("testcase"))
failed = [c.get("name") for c in cases
          if c.find("failure") is not None or c.find("error") is not None]
print(f"{len(cases) - len(failed)}/{len(cases)} tests passed")
if failed or not cases:
    print("FAILED:", ", ".join(failed) or "no tests ran")
    sys.exit(1)

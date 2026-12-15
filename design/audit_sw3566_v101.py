"""Compare manufacturer V1.0.1 pin names against exported reference symbols."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
names = 'DM1 CC11 CC21 DP2 DM2 CC12 CC22 COMP GPIO0 GPIO1 GPIO2 GPIO3 GPIO6 GPIO7 VDD5V VD VDD3V3 LG BST SW HG VIN GATE1 VBUS1 CSN1 CSP1 DSC CSP2 CSN2 GATE2 VBUS2 DP1 EPAD'.split()
expected = {str(i): name for i, name in enumerate(names, 1)}
components = json.loads((root / 'references/reference_component_audit.json').read_text(encoding='utf8'))
results = []
for c in components:
    if c.get('manufacturer_part') == 'SW3566H':
        differences = [dict(pin=p, expected=n, actual=c['pins'].get(p, {}).get('name'))
                       for p, n in expected.items() if c['pins'].get(p, {}).get('name') != n]
        results.append(dict(designator=c['designator'], differences=differences))
report = dict(source='SW3566_LCSC_search.pdf, V1.0.1, pages 3-4', expected_pins=expected,
              symbols=results, pin_names_match=bool(results) and all(not r['differences'] for r in results),
              limitations=['Names and pin numbers only; does not approve reference circuit connections',
                           'CSP2/CSN2 description polarity conflicts with names and application drawing',
                           'Actual firmware and 100W configuration remain unconfirmed'])
(root / 'sw3566_v101_pin_audit.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
print(json.dumps(dict(symbols=len(results), pin_names_match=report['pin_names_match'])))

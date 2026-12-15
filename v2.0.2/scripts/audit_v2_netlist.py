import json
import sys

nl = json.load(open(r'e:\OpenCode\多口快充模块pcb设计\v2\project\v2_schematic_netlist.json', encoding='utf-8'))
comps = nl['components']
by_des = {}
for c in comps.values():
    des = c['props'].get('Designator', '')
    assert des not in by_des, f'Duplicate designator {des}'
    by_des[des] = c

failures = []
def check(cond, msg):
    if not cond:
        failures.append(msg)

def pnet(des, pin_num):
    return by_des[des]['pinInfoMap'][str(pin_num)]['net']

# 1. Exact count == 235 (215 soldered + 20 debug header holes) & 0 unnamed $ nets
check(len(comps) == 235, f'Expected 235 components, got {len(comps)}')
unnamed = []
for des, c in sorted(by_des.items()):
    for pnum, info in c['pinInfoMap'].items():
        if info['net'].startswith('$'):
            unnamed.append((des, pnum, info['net']))
check(len(unnamed) == 0, f'Unnamed $ nets found: {unnamed}')

# 2. Distinct critical power/ground nets
power_nets = [
    'MAIN_IN_RAW', 'BUS_32V_FUSED', 'GND', 'FAN_12V',
    'C1_VIN', 'C2_VIN', 'C3_VIN', 'C4_VIN', 'A1_VIN', 'A2_VIN',
    'C1_VBUS', 'C2_VBUS', 'C3_VBUS', 'C4_VBUS', 'A1_VBUS', 'A2_VBUS',
    'C1_VOUT', 'C2_VOUT', 'C3_VOUT', 'C4_VOUT', 'A1_VOUT', 'A2_VOUT',
]
all_nets = {info['net'] for c in comps.values() for info in c['pinInfoMap'].values() if info['net']}
for n in power_nets:
    check(n in all_nets, f'Missing expected power net {n}')

# 3. Main page parts
check(pnet('J1401', '3') == 'MAIN_IN_RAW' and pnet('J1401', '4') == 'GND', 'J1401 power pins mismatch')
check(pnet('J1401', '1') == '' and pnet('J1401', '2') == '', 'J1401 mechanical pins not NC')
check(pnet('F1401', '1') == 'MAIN_IN_RAW' and pnet('F1401', '2') == 'BUS_32V_FUSED', 'F1401 nets mismatch')
check(
    (pnet('D1401', '1') == 'BUS_32V_FUSED' and pnet('D1401', '2') == 'GND')
    or (pnet('D1401', '2') == 'BUS_32V_FUSED' and pnet('D1401', '1') == 'GND'),
    'D1401 SMCJ33A connectivity mismatch',
)
for des in ['C1404', 'C1405', 'C1402', 'C1403']:
    check(pnet(des, '1') == 'BUS_32V_FUSED' and pnet(des, '2') == 'GND', f'{des} polarity mismatch')
check(pnet('R1401', '1') == 'BUS_32V_FUSED' and pnet('R1401', '2') == 'MAIN_BLEED_MID', 'R1401 mismatch')
check(pnet('R1402', '1') == 'MAIN_BLEED_MID' and pnet('R1402', '2') == 'GND', 'R1402 mismatch')
for fdes, vin in [('F801','C1_VIN'),('F901','C2_VIN'),('F1001','C3_VIN'),('F1101','C4_VIN'),('F1201','A1_VIN'),('F1301','A2_VIN')]:
    check(pnet(fdes, '1') == 'BUS_32V_FUSED' and pnet(fdes, '2') == vin, f'{fdes} branch fuse mismatch')

# 4. Type-C channels C1..C4 (SW3566H)
for k in [1, 2, 3, 4]:
    P = f'C{k}'
    u = f'U{k}01'
    check(by_des[u]['props'].get('Supplier Part') == 'C5444674', f'{u} wrong LCSC')
    check(pnet(u, '1') == f'{P}_DM' and pnet(u, '32') == f'{P}_DP', f'{u} DP/DM mismatch')
    check(pnet(u, '2') == f'{P}_CC1' and pnet(u, '3') == f'{P}_CC2', f'{u} CC mismatch')
    check(pnet(u, '8') == f'{P}_COMP' and pnet(u, '9') == f'{P}_NTC', f'{u} COMP/NTC mismatch')
    check(pnet(u, '15') == f'{P}_VDD5' and pnet(u, '17') == f'{P}_VDD3V3', f'{u} VDD mismatch')
    check(pnet(u, '18') == f'{P}_LG' and pnet(u, '19') == f'{P}_BST' and pnet(u, '20') == f'{P}_SW' and pnet(u, '21') == f'{P}_HG', f'{u} gate drive mismatch')
    check(pnet(u, '22') == f'{P}_VIN' and pnet(u, '23') == f'{P}_GATE' and pnet(u, '24') == f'{P}_VBUS_SENSE', f'{u} VIN/GATE/VBUS1 mismatch')
    check(pnet(u, '25') == f'{P}_CSN', f'{u} CSN1 mismatch')
    for pin_v in ['26', '27', '28', '29']:
        check(pnet(u, pin_v) == f'{P}_VOUT', f'{u} pin {pin_v} must be {P}_VOUT, got {pnet(u, pin_v)}')
    check(pnet(u, '33') == 'GND', f'{u} EPAD must be GND')
    check(pnet(u, '11') == f'{P}_GPIO2' and pnet(u, '12') == f'{P}_GPIO3' and pnet(u, '13') == f'{P}_GPIO6' and pnet(u, '14') == f'{P}_GPIO7', f'{u} debug GPIO mismatch')
    check(pnet(f'TP{k}01', '1') == f'{P}_GPIO6' and pnet(f'TP{k}02', '1') == f'{P}_GPIO7' and pnet(f'TP{k}03', '1') == f'{P}_GPIO2' and pnet(f'TP{k}04', '1') == f'{P}_GPIO3' and pnet(f'TP{k}05', '1') == 'GND', f'TP{k}01..05 header pinout mismatch')
    check(pnet(f'R{k}05', '1') == f'{P}_SW' and pnet(f'R{k}05', '2') == f'{P}_SNUB' and pnet(f'C{k}23', '1') == f'{P}_SNUB' and pnet(f'C{k}23', '2') == 'GND', f'{P} SW RC snubber mismatch')
    for nc_pin in ['4','5','6','7','10','16','30','31']:
        check(pnet(u, nc_pin) == '', f'{u} NC pin {nc_pin} connected to {pnet(u, nc_pin)}')

    # HS/LS MOSFETs CSD18540Q5B
    qh, ql, qs = f'Q{k}01', f'Q{k}02', f'Q{k}03'
    for dp in ['5','6','7','8']:
        check(pnet(qh, dp) == f'{P}_VIN', f'{qh} D pin {dp} mismatch')
        check(pnet(ql, dp) == f'{P}_SW', f'{ql} D pin {dp} mismatch')
    for sp in ['1','2','3']:
        check(pnet(qh, sp) == f'{P}_SW', f'{qh} S pin {sp} mismatch')
        check(pnet(ql, sp) == 'GND', f'{ql} S pin {sp} mismatch')
    check(pnet(qh, '4') == f'{P}_HG' and pnet(ql, '4') == f'{P}_LG', f'{qh}/{ql} gate mismatch')

    # Output switch BSC0702LS-MS
    check(by_des[qs]['props'].get('Supplier Part') == 'C51908845', f'{qs} wrong LCSC')
    check(pnet(qs, '5') == f'{P}_CSN' and pnet(qs, '4') == f'{P}_GATE', f'{qs} D/G mismatch')
    for sp in ['1','2','3']:
        check(pnet(qs, sp) == f'{P}_VBUS', f'{qs} S pin {sp} mismatch')

    # Solid caps polarity + Option C verification (Ck02 removed) + key passives
    check(f'C{k}02' not in by_des, f'Option C: C{k}02 must be removed')
    for cdes in [f'C{k}01']:
        check(pnet(cdes, '1') == f'{P}_VIN' and pnet(cdes, '2') == 'GND', f'{cdes} polarity mismatch')
    check(pnet(f'C{k}06', '1') == f'{P}_VOUT' and pnet(f'C{k}06', '2') == 'GND', f'C{k}06 polarity mismatch')
    check(pnet(f'C{k}13', '1') == f'{P}_VOUT' and pnet(f'C{k}13', '2') == f'{P}_CSN', f'C{k}13 CSP-CSN mismatch')
    check(pnet(f'RT{k}01', '1') == f'{P}_NTC' and pnet(f'RT{k}01', '2') == 'GND', f'RT{k}01 NTC mismatch')

    # USB-C + USBLC6-2SC6 + PESD36VS2UT
    d_esd, d_cc, j_usb = f'D{k}01', f'D{k}02', f'J{k}01'
    check(pnet(d_esd, '1') == f'{P}_DP' and pnet(d_esd, '6') == f'{P}_DP', f'{d_esd} DP mismatch')
    check(pnet(d_esd, '3') == f'{P}_DM' and pnet(d_esd, '4') == f'{P}_DM', f'{d_esd} DM mismatch')
    check(pnet(d_esd, '2') == 'GND' and pnet(d_esd, '5') == '', f'{d_esd} Pin5 VBUS MUST be NC, got {pnet(d_esd,"5")}')
    check(pnet(d_cc, '1') == f'{P}_CC1' and pnet(d_cc, '2') == f'{P}_CC2' and pnet(d_cc, '3') == 'GND', f'{d_cc} PESD mismatch')
    check(by_des[j_usb]['props'].get('Supplier Part') == 'C5815189', f'{j_usb} wrong LCSC')
    check(pnet(j_usb, 'A8') == '' and pnet(j_usb, 'B8') == '', f'{j_usb} SBU not NC')
    for vp in ['A4','A9','B4','B9']:
        check(pnet(j_usb, vp) == f'{P}_VBUS', f'{j_usb} VBUS {vp} mismatch')

# 5. Type-A channels A1, A2 (SW3516H)
for port, k in [('A1', 5), ('A2', 6)]:
    u = f'U{k}01'
    check(by_des[u]['props'].get('Supplier Part') == 'C406808', f'{u} wrong LCSC')
    check(pnet(u, '26') == 'GND', f'CRITICAL {u} Pin 26 MUST be GND, got {pnet(u, "26")}')
    check(pnet(u, '13') == 'GND' and pnet(u, '29') == 'GND', f'{u} DGND/EP mismatch')
    check(pnet(u, '6') == f'{port}_VOUT' and pnet(u, '7') == f'{port}_VOUT' and pnet(u, '9') == f'{port}_VOUT', f'{u} CSPC/CSNC/CSPA mismatch')
    check(pnet(u, '8') == f'{port}_CSNA' and pnet(u, '11') == f'{port}_VBUS_SENSE' and pnet(u, '23') == f'{port}_GATE', f'{u} CSNA/VBUSA/GATEA mismatch')
    check(pnet(f'R{k}07', '1') == f'{port}_VBUS' and pnet(f'R{k}07', '2') == f'{port}_VBUS_SENSE', f'R{k}07 VBUSA 220R mismatch')
    check(pnet(f'R{k}06', '1') == f'{port}_BST' and pnet(f'R{k}06', '2') == f'{port}_BST_CAP' and pnet(f'C{k}12', '1') == f'{port}_BST_CAP', f'R{k}06 BST 2.2R mismatch')
    check(pnet(f'R{k}05', '1') == f'{port}_SW' and pnet(f'R{k}05', '2') == f'{port}_SNUB' and pnet(f'C{k}23', '1') == f'{port}_SNUB' and pnet(f'C{k}23', '2') == 'GND', f'{port} SW RC snubber mismatch')
    check(pnet(u, '27') == f'{port}_DP' and pnet(u, '28') == f'{port}_DM' and pnet(u, '24') == f'{port}_NTC', f'{u} DP/DM/NTC mismatch')
    for nc_pin in ['1','2','3','4','5','10','22']:
        check(pnet(u, nc_pin) == '', f'{u} NC pin {nc_pin} connected to {pnet(u, nc_pin)}')

    qh, ql, qs = f'Q{k}01', f'Q{k}02', f'Q{k}04'
    for dp in ['5','6','7','8']:
        check(pnet(qh, dp) == f'{port}_VIN' and pnet(ql, dp) == f'{port}_SW', f'{qh}/{ql} D mismatch')
    for sp in ['1','2','3']:
        check(pnet(qh, sp) == f'{port}_SW' and pnet(ql, sp) == 'GND', f'{qh}/{ql} S mismatch')
    check(pnet(qs, '5') == f'{port}_CSNA' and pnet(qs, '4') == f'{port}_GATE', f'{qs} D/G mismatch')
    for sp in ['1','2','3']:
        check(pnet(qs, sp) == f'{port}_VBUS', f'{qs} S mismatch')

    check(pnet(f'C{k}01', '1') == f'{port}_VIN' and pnet(f'C{k}01', '2') == 'GND', f'C{k}01 polarity mismatch')
    check(pnet(f'C{k}06', '1') == f'{port}_VOUT' and pnet(f'C{k}06', '2') == 'GND', f'C{k}06 polarity mismatch')
    check(pnet(f'R{k}04', '1') == f'{port}_NTC' and pnet(f'R{k}04', '2') == f'{port}_NTC_SERIES', f'R{k}04 mismatch')
    check(pnet(f'RT{k}01', '1') == f'{port}_NTC_SERIES' and pnet(f'RT{k}01', '2') == 'GND', f'RT{k}01 mismatch')

    d_esd, j_usb = f'D{k}01', f'J{k}01'
    check(pnet(d_esd, '1') == f'{port}_DP' and pnet(d_esd, '6') == f'{port}_DP', f'{d_esd} DP mismatch')
    check(pnet(d_esd, '3') == f'{port}_DM' and pnet(d_esd, '4') == f'{port}_DM', f'{d_esd} DM mismatch')
    check(pnet(d_esd, '2') == 'GND' and pnet(d_esd, '5') == '', f'{d_esd} Pin5 VBUS MUST be NC')
    check(pnet(j_usb, '1') == f'{port}_VBUS' and pnet(j_usb, '2') == f'{port}_DM' and pnet(j_usb, '3') == f'{port}_DP', f'{j_usb} pins mismatch')
    for gp in ['4','5','6']:
        check(pnet(j_usb, gp) == 'GND', f'{j_usb} GND {gp} mismatch')

# 6. Aux 12V LM5164 (U701)
check(pnet('U701', '1') == 'GND' and pnet('U701', '9') == 'GND', 'U701 GND/EP mismatch')
check(pnet('U701', '2') == 'BUS_32V_FUSED' and pnet('U701', '3') == 'BUS_32V_FUSED', 'U701 VIN/EN mismatch')
check(pnet('U701', '4') == 'AUX_RON' and pnet('U701', '5') == 'AUX_FB' and pnet('U701', '6') == '', 'U701 RON/FB/PGOOD mismatch')
check(pnet('U701', '7') == 'AUX_BST' and pnet('U701', '8') == 'AUX_SW', 'U701 BST/SW mismatch')
check(pnet('L701', '1') == 'AUX_SW' and pnet('L701', '2') == 'FAN_12V', 'L701 mismatch')
check(pnet('R701', '1') == 'AUX_RON' and pnet('R701', '2') == 'GND', 'R701 mismatch')
check(pnet('R702', '1') == 'FAN_12V' and pnet('R702', '2') == 'AUX_FB', 'R702 mismatch')
check(pnet('R703', '1') == 'AUX_FB' and pnet('R703', '2') == 'GND', 'R703 mismatch')
check(pnet('R704', '1') == 'AUX_SW' and pnet('R704', '2') == 'AUX_RIPPLE', 'R704 mismatch')
check(pnet('C706', '1') == 'AUX_RIPPLE' and pnet('C706', '2') == 'FAN_12V', 'C706 mismatch')
check(pnet('C707', '1') == 'AUX_RIPPLE' and pnet('C707', '2') == 'AUX_FB', 'C707 mismatch')
check(pnet('J701', '1') == 'GND' and pnet('J701', '2') == 'FAN_12V' and len(by_des['J701']['pinInfoMap']) == 2, 'J701 PH2.0-2P mismatch')

if failures:
    print(f'AUDIT FAILED ({len(failures)} issues):')
    for f in failures:
        print('  -', f)
    sys.exit(1)
else:
    print(f'AUDIT PASSED 100%! Verified all {len(comps)} components, {len(all_nets)} named nets, 0 unnamed $ nets.')

// Parametric OpenSCAD Twin: Modular Stackable FDM Enclosure
// PSU v2.2.1 (150x100mm) + Mid Thermal Duct + Charger v2.0.2 (100x100mm)
$fn = 48;

// Tunable FDM Tolerances (mm)
xy_clr = 0.4;
dove_slip_xy = 0.25;
dove_slip_z = 0.2;
dove_y1 = 4.7;
dove_y2 = 95.3;
dove_neck_w = 6.4;
dove_base_w = 9.6;
dove_h = 3.0;

// Stacked World Offsets
chg_dx = 50.0;
chg_z0 = 87.5;

module preview_stacked() {
  color("#2E3846") import("stl/psu_bottom_tray.stl");
  color("#CD6E2D") import("stl/psu_cable_clamp_ac.stl");
  color("#CD6E2D") import("stl/psu_cable_clamp_dc.stl");
  color("#485666") import("stl/psu_top_shell.stl");
  color("#2A8A98") import("stl/mid_thermal_duct.stl");
  translate([chg_dx, 0, chg_z0]) {
    color("#D79B32") import("stl/charger_dock_rail_front.stl");
    color("#D79B32") import("stl/charger_dock_rail_back.stl");
    color("#34404E") import("stl/charger_bottom_tray.stl");
    color("#4480B4") import("stl/charger_usb_bezel.stl");
    color("#5C6C7E") import("stl/charger_top_canopy.stl");
  }
}

preview_stacked();

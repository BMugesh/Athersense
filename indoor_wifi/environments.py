"""Indoor room layouts and RF material attenuation specifications at 5 GHz."""

from __future__ import annotations

from typing import Dict, List

from indoor_wifi.contracts import AccessPointConfig, IndoorObstacle, MaterialSpec, RoomLayout

MATERIALS_5GHZ: Dict[str, MaterialSpec] = {
    "drywall": MaterialSpec("drywall", penetration_loss_db=3.5, reflection_coeff=0.35, description="Interior plasterboard wall"),
    "glass": MaterialSpec("glass", penetration_loss_db=2.5, reflection_coeff=0.45, description="Office glass partition"),
    "wood": MaterialSpec("wood", penetration_loss_db=4.5, reflection_coeff=0.30, description="Wooden desk/partition"),
    "concrete": MaterialSpec("concrete", penetration_loss_db=14.0, reflection_coeff=0.65, description="Structural concrete wall/pillar"),
    "metal_rack": MaterialSpec("metal_rack", penetration_loss_db=24.0, reflection_coeff=0.85, description="Industrial steel shelving rack"),
    "human_body": MaterialSpec("human_body", penetration_loss_db=12.0, reflection_coeff=0.22, description="Human torso shadow attenuation (5 GHz)"),
}


def get_room_layout(layout_id: str) -> RoomLayout:
    """Return a deterministic indoor room layout by ID."""
    layouts = build_all_layouts()
    if layout_id not in layouts:
        raise KeyError(f"Unknown indoor layout_id: {layout_id}. Available: {sorted(layouts)}")
    return layouts[layout_id]


def build_all_layouts() -> Dict[str, RoomLayout]:
    """Return train/in-domain layouts and held-out unseen evaluation layouts."""
    return {
        "LIVING_ROOM": RoomLayout(
            layout_id="LIVING_ROOM",
            width_m=10.0,
            depth_m=8.0,
            height_m=2.8,
            wall_material="drywall",
            obstacles=(
                IndoorObstacle("SOFA_01", 3.5, 4.8, 6.2, 5.8, material="wood", height_m=0.9),
                IndoorObstacle("COLUMN_01", 4.8, 2.2, 5.3, 2.7, material="concrete", height_m=2.8),
            ),
            access_points=(
                AccessPointConfig("AP_WEST", (0.8, 4.0), tx_power_dbm=20.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_NORTH", (5.0, 7.5), tx_power_dbm=20.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_EAST", (9.2, 3.8), tx_power_dbm=19.0, num_beams=8, max_devices=3),
            ),
            client_positions=(
                ("DEV_TV", (8.2, 6.2)),
                ("DEV_LAPTOP", (6.5, 1.8)),
                ("DEV_TABLET", (2.6, 6.6)),
            ),
            is_heldout_layout=False,
        ),
        "SMART_OFFICE": RoomLayout(
            layout_id="SMART_OFFICE",
            width_m=14.0,
            depth_m=10.0,
            height_m=3.0,
            wall_material="glass",
            obstacles=(
                IndoorObstacle("DESK_BANK_A", 4.5, 3.2, 6.5, 4.4, material="wood", height_m=1.2),
                IndoorObstacle("GLASS_WALL_1", 7.8, 0.2, 8.0, 5.2, material="glass", height_m=2.6),
                IndoorObstacle("PILLAR_C", 9.6, 5.8, 10.2, 6.4, material="concrete", height_m=3.0),
            ),
            access_points=(
                AccessPointConfig("AP_SW", (1.2, 1.2), tx_power_dbm=21.0, num_beams=8, max_devices=2),
                AccessPointConfig("AP_NW", (2.0, 8.8), tx_power_dbm=21.0, num_beams=8, max_devices=2),
                AccessPointConfig("AP_EAST", (12.8, 5.0), tx_power_dbm=21.0, num_beams=8, max_devices=2),
            ),
            client_positions=(
                ("DEV_WS1", (6.8, 8.2)),
                ("DEV_WS2", (11.5, 2.5)),
                ("DEV_WS3", (11.2, 8.4)),
                ("DEV_CONF", (5.6, 1.8)),
            ),
            is_heldout_layout=False,
        ),
        "INDUSTRIAL_BAY": RoomLayout(
            layout_id="INDUSTRIAL_BAY",
            width_m=18.0,
            depth_m=12.0,
            height_m=5.5,
            wall_material="concrete",
            obstacles=(
                IndoorObstacle("METAL_RACK_1", 5.2, 3.0, 6.2, 8.0, material="metal_rack", height_m=3.8),
                IndoorObstacle("METAL_RACK_2", 11.2, 3.8, 12.2, 9.2, material="metal_rack", height_m=3.8),
            ),
            access_points=(
                AccessPointConfig("AP_GATE", (1.0, 6.0), tx_power_dbm=23.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_SOUTH", (9.0, 0.8), tx_power_dbm=23.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_NORTH", (9.0, 11.2), tx_power_dbm=23.0, num_beams=8, max_devices=3),
            ),
            client_positions=(
                ("AGV_01", (8.8, 6.0)),
                ("SENSOR_02", (15.5, 5.5)),
                ("ROBOT_03", (15.0, 9.8)),
            ),
            is_heldout_layout=False,
        ),
        # Unseen held-out evaluation layouts (never used for training forecasting models!)
        "CONFERENCE_ROOM": RoomLayout(
            layout_id="CONFERENCE_ROOM",
            width_m=12.0,
            depth_m=9.0,
            height_m=3.0,
            wall_material="drywall",
            obstacles=(
                IndoorObstacle("CONF_TABLE", 4.2, 3.6, 7.8, 5.4, material="wood", height_m=0.8),
                IndoorObstacle("PART_PILLAR", 3.0, 6.8, 3.5, 7.3, material="concrete", height_m=3.0),
            ),
            access_points=(
                AccessPointConfig("AP_FRONT", (1.0, 4.5), tx_power_dbm=20.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_SIDE", (6.0, 8.4), tx_power_dbm=20.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_BACK", (11.0, 4.0), tx_power_dbm=20.0, num_beams=8, max_devices=3),
            ),
            client_positions=(
                ("LAPTOP_A", (9.5, 2.2)),
                ("LAPTOP_B", (9.2, 6.8)),
                ("DISPLAY_C", (2.6, 1.8)),
            ),
            is_heldout_layout=True,
        ),
        "CORRIDOR_LAB": RoomLayout(
            layout_id="CORRIDOR_LAB",
            width_m=16.0,
            depth_m=7.0,
            height_m=3.2,
            wall_material="concrete",
            obstacles=(
                IndoorObstacle("BENCH_1", 6.5, 2.6, 7.5, 5.2, material="metal_rack", height_m=2.1),
            ),
            access_points=(
                AccessPointConfig("AP_L", (1.0, 3.5), tx_power_dbm=21.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_MID", (8.0, 0.7), tx_power_dbm=21.0, num_beams=8, max_devices=3),
                AccessPointConfig("AP_R", (15.0, 3.5), tx_power_dbm=21.0, num_beams=8, max_devices=3),
            ),
            client_positions=(
                ("LAB_NODE_1", (11.8, 3.8)),
                ("LAB_NODE_2", (13.8, 1.8)),
                ("LAB_NODE_3", (4.5, 5.6)),
            ),
            is_heldout_layout=True,
        ),
    }


def list_train_layout_ids() -> List[str]:
    return [k for k, v in build_all_layouts().items() if not v.is_heldout_layout]


def list_heldout_layout_ids() -> List[str]:
    return [k for k, v in build_all_layouts().items() if v.is_heldout_layout]

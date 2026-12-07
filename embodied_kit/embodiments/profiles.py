"""机器人画像：部件怎样由 URDF 关节组成、接受哪些指令粒度、相机与控制频率。

关节名、限位和速度上限一律由 scripts/extract_robot_spec.py 从 URDF 读出，写进 specs/<name>.json；这里只放
URDF 里没有的约定（部件划分、语义指令、相机、控制频率）。每个数值的出处写在 notes 里。
"""
from __future__ import annotations

PROFILES = {
    "g2_crsb_90d": {
        "display_name": "智元 G2（G2_crsB_90D 移动版，双臂 + 平行夹爪）",
        # genie sim 评测按 30 Hz 控制步推进（maxinsights_sim_self p110_a2a_episode.sh 的 BMK_CONTROL_HZ 缺省 30）
        "control_hz": 30.0,
        "max_action_rows": None,
        "default_urdf": "genie_sim_maxinsights/source/geniesim_benchmark/src/geniesim_benchmark/app/robot_cfg/"
                        "G2_crsB_90D/G2_crsB_90D.urdf",
        "parts": [
            {"name": "left_arm", "kind": "arm", "joint_regex": r"^idx2[1-7]_arm_l_joint[1-7]$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["eef_pose"]},
            {"name": "right_arm", "kind": "arm", "joint_regex": r"^idx6[1-7]_arm_r_joint[1-7]$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["eef_pose"]},
            {"name": "left_gripper", "kind": "gripper", "joint_regex": None, "granularity": ["semantic"],
             "semantic_commands": ["open", "close", "closure"],
             "notes": "单值驱动：0 全开、-0.91 全合（configs/skills/g2crsb90d.json），统一接口里用 closure 0..1"},
            {"name": "right_gripper", "kind": "gripper", "joint_regex": None, "granularity": ["semantic"],
             "semantic_commands": ["open", "close", "closure"],
             "notes": "同 left_gripper"},
            {"name": "torso", "kind": "torso", "joint_regex": r"^idx0[1-5]_body_joint[1-5]$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["posture", "look_at"],
             "notes": "腰 / 躯干升降与俯仰；set_posture、look_at 技能走语义级"},
            {"name": "head", "kind": "head", "joint_regex": r"^idx1[1-3]_head_joint[1-3]$",
             "granularity": ["joint"]},
            {"name": "base", "kind": "base", "joint_regex": None, "granularity": ["semantic"],
             "semantic_commands": ["velocity", "delta", "goal"],
             "notes": "四轮底盘；评测里按 POSE_DELTA 分步移动（navigation/），agent 不直接给轮速"},
        ],
        "cameras": [
            {"name": "head", "mount": "head"},
            {"name": "hand_left", "mount": "left wrist"},
            {"name": "hand_right", "mount": "right wrist"},
        ],
    },
    "g1_dex3": {
        "display_name": "宇树 G1（29 自由度）+ Dex3 灵巧手",
        # HumanoidArena / SONIC 控制频率 50 Hz（rax-humanoid-arena services/humanoid/robot.py CONTROL_HZ）
        "control_hz": 50.0,
        "max_action_rows": 100,
        "default_urdf": "rax/RoboDojo/third_party/curobo/curobo/content/assets/robot/g1/"
                        "g1_29dof_with_hand_rev_1_0.urdf",
        "parts": [
            {"name": "legs", "kind": "legs",
             "joint_regex": r"^(left|right)_(hip_(pitch|roll|yaw)|knee|ankle_(pitch|roll))_joint$",
             "granularity": ["semantic"], "semantic_commands": ["stand", "walk_to", "squat", "velocity"],
             "notes": "步行与平衡由 SONIC 全身控制器负责，agent 不给腿部关节目标"},
            {"name": "waist", "kind": "waist", "joint_regex": r"^waist_(yaw|roll|pitch)_joint$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["posture"]},
            {"name": "left_arm", "kind": "arm",
             "joint_regex": r"^left_(shoulder_(pitch|roll|yaw)|elbow|wrist_(roll|pitch|yaw))_joint$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["eef_pose"]},
            {"name": "right_arm", "kind": "arm",
             "joint_regex": r"^right_(shoulder_(pitch|roll|yaw)|elbow|wrist_(roll|pitch|yaw))_joint$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["eef_pose"]},
            {"name": "left_hand", "kind": "hand", "joint_regex": r"^left_hand_(thumb_[0-2]|index_[01]|middle_[01])_joint$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["open", "close", "pinch", "power", "lateral"],
             "notes": "Dex3：每只手 7 个转动关节（thumb 0–2、index 0–1、middle 0–1）"},
            {"name": "right_hand", "kind": "hand", "joint_regex": r"^right_hand_(thumb_[0-2]|index_[01]|middle_[01])_joint$",
             "granularity": ["joint", "semantic"], "semantic_commands": ["open", "close", "pinch", "power", "lateral"],
             "notes": "同 left_hand"},
        ],
        # HumanoidArena 前置相机 640x480（rax-humanoid-arena services/humanoid/robot.py IMAGE_SIZE）
        "cameras": [{"name": "cam_front", "width": 640, "height": 480, "mount": "head"}],
    },
}

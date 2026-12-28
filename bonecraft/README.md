# BoneCraft · [Download 9.14.0 (ZIP)](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/bonecraft-v9.14.0/BoneCraft-BFA-9.14.0.zip)

BoneCraft helps you turn a humanoid mesh into a character you can pose and animate in **Bforartists**. If your character already has a rig, you can transfer motion from another character or make a separate skeleton for export.

[Watch the 5-minute walkthrough](docs/tutorials/ikfk-beginner.md#watch-and-practice) · [Release notes](../docs/bonecraft/releases/9.14.0/RELEASE-NOTES.md)

For mechanical rigs, start with [loose-part grouping and origin placement](docs/manual/en/07-mechanisms.md#prepare-an-imported-mesh). Choose **BoneCraft → Rigging → Unlock Object Modes** to alternate between meshes and pose bones in the viewport. With the armature in Pose Mode, select one mesh and Shift-click the target bone. Check both names in **Rigging**, then click **Mesh to Bone**. The part stays in place and follows the bone without weights. Choose **Lock Object Modes** to restore the selection restriction.

Open [**Rigging → Add Joint Constraints**](docs/manual/en/07-mechanisms.md#add-joint-constraints) in Pose Mode and choose **Preset Joints** or **Custom Joints**. **Custom Joints** edits constraints independently. Expand **Transform Locks** below either section to edit native padlocks. [**Add Rig Handles**](docs/manual/en/07-mechanisms.md#add-rig-handles) includes **Add FK Handle**, **Add IK Handle** and **Add IK/FK Handles**. [Shape Library](docs/manual/en/07-mechanisms.md#shape-library) · [Bake Rig](docs/manual/en/07-mechanisms.md#bake-rig) · [Auto Control Rig](docs/manual/en/07-mechanisms.md#auto-control-rig) fits FK handles to selected joints or the whole armature. [IK/FK Creator](docs/manual/en/07-mechanisms.md#ikfk-creator) adds a target and a viewport switch. [**Bone Management**](docs/manual/en/05-rig-tools.md#bone-management) selects, renames and organizes bones. Open **Rig Builder → Generated Rig** for picker setup and visibility bookmarks.

## What it does

| Starting point | What BoneCraft helps you do |
| --- | --- |
| A humanoid mesh, including a VRoid or VRM character | Review detected joints, generate a skeleton and skin weights, then pose the arms, legs and face with animation controls. |
| Two characters with different skeletons | Match bones, correct uncertain assignments and preview how a pose transfers before baking the motion. |
| A finished control rig | Copy the bones that move the mesh, along with optional meshes and animation. Keep the original rig editable. |
| A prop or machine | Build hinges, sliders, pistons and linked gears with the Mechanisms tools. |

## Compatibility

- **Host** — BoneCraft requires Bforartists and was tested on 5.2.0. For standard Blender, see [BoneForge](https://github.com/Axleonex/BoneForge_ALTERNATIVE_CATS_for_5.0_Blender).
- **Rigs** — You can use the Auto-Rig Wizard and Basic Humanoid starter without Rigify. Other starter rigs require Rigify. Rig Preparation was tested with a generated Rigify human and the Auto-Rig Pro Mike character. Custom bone names may need manual matching.
- **Export** — Profiles include Unity, Unreal, Godot, VRChat, FBX and glTF. Check the baked result if your rig uses stretch or shear. [Rig preparation guide](docs/rig-preparation.md)

## Install

1. In Bforartists, open **Edit → Preferences → Add-ons → Install from Disk**.
2. Select the downloaded ZIP and enable **BoneCraft**.
3. Press **T** in the 3D Viewport to open the left Tool Shelf. Start with **Rig Builder** for a new rig or **Rig Builder → Retarget Animation → Rig Preparation** for an existing one.

Updating from an older version? Save your work, disable and remove the old add-on, then restart Bforartists before installing the new ZIP.

[Manual and translations](docs/README.md) · [IK/FK practice scene](examples/ikfk/BoneCraft-IK-FK-Practice.blend) · [Release history](../docs/bonecraft/releases/) · [GPL v2.0 or later](LICENSE)

BoneCraft was built with substantial AI assistance and is under active development. If you encounter a problem, include your Bforartists version and the steps to reproduce it in your [issue report](https://github.com/Axleonex/B4Artists_Toolkit/issues).

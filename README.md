# B4Artists Toolkit

Anim Assist, Ghost Tool and BoneCraft are independent add-ons for **Bforartists**. Install any one of them or use them together.

## Download

| Add-on | Download ZIP | What it does |
| --- | --- | --- |
| [**Anim Assist**](#anim-assist) | [12.11.3](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/anim-assist-v12.11.3/b4_anim_assist_v12.11.3.zip) | Edit keyframes, retime animation and sync lip movements to audio. |
| [**Ghost Tool**](#ghost-tool) | [4.3.3](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/ghost-v4.3.3/b4_ghost_tool_v4.3.3.zip) | Compare poses, trace motion paths and adjust animation arcs in the viewport. |
| [**BoneCraft**](#bonecraft) | [9.30.4](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/bonecraft-v9.30.4/BoneCraft-BFA-9.30.4.zip) | Rig characters and mechanical parts, transfer animation and prepare rigs for export. |

Click a version number to download the ZIP. In Bforartists, open **Edit → Preferences → Add-ons → Install from Disk** and select the ZIP.

[Release notes and previous versions](https://github.com/Axleonex/B4Artists_Toolkit/releases)

## Features

### Anim Assist

Animation tools for key editing, breakdowns, retiming, matching, mirroring, baking, layers and lipsync. Seven Timeline families expose 96 searchable actions. Ten configurable numeric tools offer inline or popout sliders in a row at the bottom of the Timeline, with per-tool settings and user-named layouts. A stage dropdown (All, Block, Spline, Polish, Deliver) gives each animation phase its own customisable toolset; Find searches every tool and Hover Explainers can be Full, Short or Off. Includes editor-specific NLA, Graph and Dope Sheet sidebars, plus adaptive Drivers controls for response curves, native settings and diagnostics. Inspired by Maya's AnimBot.

### Ghost Tool

Direct viewport tools with hold-open settings, separate Before/Ahead sample counts, persistent marker dragging and explicit Wire/Solid styles. Ghost keyframe visualization and manipulation: generates draggable in-between markers in 3D space and recalculates f-curves live. Includes onion skinning, motion trails, easing presets, snapshots, Physics Feel archetypes, and Visual Diff Mode. Persistent Top Toolbar, right sidebar and left Tool Shelf locations share feature controls. Marker and Compare target names fold independently. Cached visibility controls preserve previews. Ghosts pause during native gestures and refresh after animation edits settle. Live marker and skin updates default off.

### BoneCraft

Choose **One Click Rig** for a humanoid, adjust detected joints in the **Rigging Wizard**, or start from a **Premade Rig**. The wizard includes [31 generation presets](bonecraft/docs/rig-builder-9.30.md) for animation and export. BoneCraft also supports IK/FK switching, mechanical rigs and animation retargeting. [Manual](bonecraft/docs/README.md) · [9.30.4 release notes](docs/bonecraft/releases/9.30.4/RELEASE-NOTES.md)

BoneCraft is the **advanced version of [BoneForge](https://github.com/Axleonex/BoneForge_ALTERNATIVE_CATS_for_5.0_Blender)**, the free rigging and avatar add-on for standard Blender. It includes everything in BoneForge plus advanced rigging tools that are not available in the open Blender version (see the comparison in [`docs/bonecraft/`](docs/bonecraft/)). It is a separate, optional add-on for rigging characters before you animate them with the tools above. You don't need it to use Anim Assist or Ghost Tool, and they don't need it.

See [`docs/bonecraft/`](docs/bonecraft/) for a short guide.

## Browse the source

The unpacked, readable source for each tool is in this repository so you can read it on GitHub without downloading anything:

- [`anim_assist/`](anim_assist/) — Anim Assist source (`core/`, `operators/`, `ui/`, `tests/`)
- [`ghost_tool/`](ghost_tool/) — Ghost Tool source
- [`bonecraft/boneforge/`](bonecraft/boneforge/) — BoneCraft source includes [mechanical part preparation](bonecraft/docs/manual/en/07-mechanisms.md#prepare-an-imported-mesh) and **Mesh to Bone** in **BoneCraft → Rigging**. Use [Add Joint Constraints](bonecraft/docs/manual/en/07-mechanisms.md#add-joint-constraints) for **Preset Joints**, custom constraints and optional live transform locks. [Overview](bonecraft/docs/manual/en/05-rig-tools.md#overview) groups rig checks and lets you select affected bones or meshes. [Add Rig Handles](bonecraft/docs/manual/en/07-mechanisms.md#add-rig-handles) includes **Add FK Handle**, **Add IK Handle** and **Add IK/FK Handles**. [Shape Library](bonecraft/docs/manual/en/07-mechanisms.md#shape-library) · [Bake Rig](bonecraft/docs/manual/en/07-mechanisms.md#bake-rig) · [Auto Control Rig](bonecraft/docs/manual/en/07-mechanisms.md#auto-control-rig) fits FK handles to selected joints or the whole armature. [IK/FK Rigging](bonecraft/docs/manual/en/07-mechanisms.md#ikfk-rigging) separates **Create New** and **Edit Existing**. Pick a rig by name to change its [viewport switch](bonecraft/docs/manual/en/07-mechanisms.md#viewport-switch) with editable labels and shapes. [Bone Management](bonecraft/docs/manual/en/05-rig-tools.md#bone-management) handles selection, naming and visibility. Rig Builder now includes Generated Rig and Retarget Animation.

## Documentation

- [Anim Assist manuals](docs/anim_assist/) · [Six translated manuals (12.11.2)](https://github.com/Axleonex/B4Artists_Toolkit/blob/anim-assist-v12.11.2/docs/anim_assist/translations/README.md)
- [Ghost Tool manuals](docs/ghost_tool/) · [Translated manuals (4.3.1)](docs/ghost_tool/translations/README.md)
- [BoneCraft manuals](bonecraft/docs/) · [Rig preparation](bonecraft/docs/rig-preparation.md) · [Export naming guide](bonecraft/docs/export-bone-naming.md)

## Requirements

- Anim Assist, Ghost Tool and BoneCraft require Bforartists.

## Report a problem

[Open an issue](https://github.com/Axleonex/B4Artists_Toolkit/issues) with a screenshot and the steps that caused it.

## License

Released under the **GNU General Public License v2.0 or later** — see [`LICENSE`](LICENSE).

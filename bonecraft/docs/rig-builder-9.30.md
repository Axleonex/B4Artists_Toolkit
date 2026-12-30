# BoneCraft 9.30.4 • Software presets

In **Rig Builder → Rigging Wizard**, choose your body and limb controls, then fit markers as usual. At **Review**, click **BoneCraft Default** to search by app or category or press **Generate Rig** to keep the standard build. Face-only builds bypass humanoid targets.

## Choosing a preset

The numbers are BoneCraft starting values. Spine counts include the hips. Weights are the maximum number of bone influences per vertex. The working skeleton keeps its BoneCraft names. Files use the selected mapping on disposable copies.

### General

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| BoneCraft Default | 3 / 1 | 4 | Existing export workflow |
| Simple Humanoid | 2 / 1 | 4 | FBX, BoneCraft naming guide, rest pose |
| Custom | Current | Current | Keep current settings and use BoneCraft names in FBX |

### Game Engines

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| Unity Humanoid | 3 / 1 | 4 | FBX, Unity naming guide, T-pose |
| Unity Generic | 3 / 1 | 4 | FBX, BoneCraft naming guide, root, rest pose |
| Unreal Engine 4 | 4 / 1 | 4 | FBX, Unreal naming guide, root, rest pose |
| Unreal Engine 5 Manny/Quinn | 6 / 2 | 8 | FBX, Unreal naming guide, root, rest pose |
| Godot | 3 / 1 | 4 | GLB, Godot naming guide, root, rest pose |

### Animation

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| Cascadeur | 4 / 1 | 8 | FBX, Mixamo naming guide, rest pose |
| Mixamo Retargeting | 4 / 1 | 4 | FBX, Mixamo naming guide, rest pose |
| Blender | 4 / 1 | 8 | Local rig with volume preservation |
| Rigify | 4 / 2 | 8 | Local skeleton to guide a separate Rigify metarig |
| Maya HumanIK | 4 / 1 | 8 | FBX, HumanIK naming guide, root, T-pose. Map the skeleton in HumanIK. |
| MotionBuilder | 4 / 1 | 4 | FBX, HumanIK naming guide, root, T-pose. Characterize the skeleton in MotionBuilder. |

### Social VR

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| VRChat PC | 3 / 1 | 4 | FBX, Unity naming guide, T-pose |
| VRChat Quest | 3 / 1 | 2 | FBX, Unity naming guide, T-pose |
| ChilloutVR | 3 / 1 | 4 | FBX, Unity naming guide, T-pose. Finish setup in the ChilloutVR CCK. |
| Resonite | 3 / 1 | 4 | FBX, Unity naming guide, root, T-pose. Finish avatar setup in Resonite. |

### VTubing

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| VRM 0.x | 3 / 1 | 4 | FBX, Unity naming guide, T-pose. Convert the FBX to VRM 0.x. |
| VRM 1.0 | 4 / 1 | 4 | FBX, Unity naming guide, T-pose. Convert the FBX to VRM 1.0. |
| VSeeFace | 3 / 1 | 4 | FBX, Unity naming guide, T-pose. Convert the FBX to VRM 0.x. |
| Warudo | 4 / 1 | 4 | FBX, Unity naming guide, T-pose. Convert the FBX to VRM 1.0. |

### Character Creation

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| Character Creator | 4 / 2 | 8 | FBX, CC naming guide, T-pose. For retargeting. Check joint mapping after import. |
| DAZ Genesis 8 | 5 / 2 | 8 | FBX, G8 naming guide, rest pose. For retargeting. Check joint mapping after import. |
| DAZ Genesis 9 | 5 / 2 | 8 | FBX, G9 naming guide, rest pose. For retargeting. Check joint mapping after import. |

### Motion Capture

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| Rokoko | 4 / 1 | 4 | FBX, HumanIK naming guide, T-pose. For retargeting. Check joint mapping after import. |
| Xsens | 5 / 1 | 4 | FBX, Xsens naming guide, T-pose. For retargeting. Check joint mapping after import. |
| BVH Humanoid | 3 / 1 | 4 | FBX, HumanIK naming guide, rest pose. Retarget BVH motion onto this rig. |

### Other Platforms

| Preset | Spine / neck | Weights | Output |
| --- | --- | --- | --- |
| Roblox R15 | 2 / 1 | 4 | FBX, R15 naming guide, root, rest pose. Map body parts in Roblox Studio. |
| Source Engine | 4 / 1 | 4 | FBX, ValveBiped naming guide, root, rest pose. Convert and compile for Source. |
| MMD | 3 / 1 | 4 | FBX, MMD naming guide, root, rest pose. Convert the FBX to PMX for MMD. |

## Editing and exporting

**Generation Settings** lets you edit the skeleton, skinning and optional controls. To keep a target’s export naming, edit it in place. Choosing **Custom** opens the controls with your current values and uses generic FBX naming. **Save Custom Preset** stores a named copy under the Bforartists user configuration folder in `bonecraft/rig-presets`. Names are unique. Search the same list to reuse a custom preset across files. Presets leave the marker positions, finger count, rig type and IK/FK mode alone. Choosing a different preset replaces generation settings, so save changes you want to keep first.

**Export FBX** or **Export GLB** appears after generating a software-specific build. Later, select the rig or bound mesh and use **File → Export → Export Character**. Rest-only export uses the target pose. Include Active Action uses the authored rest pose and animation. One Click Rig and Premade Rigs are independent.

## Scope

These are retargeting and export starting points. Unreal targets use a fitted BoneCraft hierarchy and need retargeting for mannequin animations. Mixamo naming is for animation mapping. Cascadeur uses the same naming with a higher influence budget. Check joint assignments after import. VRChat SDK setup, avatar performance, materials, visemes and upload remain separate. Optional Build Control Rig converts the skeleton to BoneCraft's animation controls and can change the spine layout. Export before that conversion for the preset's exact segment counts.

The naming guides map major joints. Extra bones may remain, including fingers and neck joints in the R15 guide. Body segmentation, constraints and application-specific metadata need separate setup. Rigify requires its own metarig. BVH Humanoid prepares an FBX skeleton for retargeting. It does not write BVH clips. The VRM and MMD presets need a converter. Matching settings can be intentional, as with VRM 0.x and VSeeFace.

See [VSeeFace supported avatars](https://www.vseeface.icu/), [Warudo character formats](https://docs.warudo.app/docs/assets/character), [Roblox body parts](https://create.roblox.com/docs/reference/engine/enums/BodyPartR15) and [VRChat rig requirements](https://creators.vrchat.com/avatars/rig-requirements/).

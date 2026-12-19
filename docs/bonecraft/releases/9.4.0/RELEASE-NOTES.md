# BoneCraft 9.4.0

Open **BoneCraft > Setup Rigging > Retarget > Rig Preparation** in Bforartists. [Rig preparation guide](../../../../bonecraft/docs/rig-preparation.md)

- Match bones automatically, review ambiguous or duplicate matches, and save manual corrections with the rig pair.
- Preview rest-pose calibration on a separate skeleton. Adjust facing before baking mapped motion.
- Create a deform-only copy with the original bone names, optional skinned meshes and optional animation baking. Select the copy and its meshes together for export.
- Prepare generated Rigify and Auto-Rig Pro rigs through the same workflow.

In **Edit > Preferences > Add-ons**, choose **Install from Disk** and select [`BoneCraft-BFA-9.4.0.zip`](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/bonecraft-v9.4.0/BoneCraft-BFA-9.4.0.zip). Enable BoneCraft after installation. [Package receipt](package-receipt.json)

The installed ZIP passed focused checks in Bforartists 5.2.0 using the CesiumMan walk, a generated Rigify rig, the Auto-Rig Pro Mike sample, and an FBX round trip. The Mike bake showed a small deformation difference around the elbows where the original uses shear. Wider coverage and hands-on review remain open. Seven legacy test modules fail on both this build and 9.3.2.

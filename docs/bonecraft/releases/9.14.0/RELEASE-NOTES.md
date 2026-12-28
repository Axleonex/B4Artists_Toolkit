# BoneCraft 9.14.0

Save your project. In Bforartists use **Preferences → Install from Disk** to install `BoneCraft-BFA-9.14.0.zip`, enable BoneCraft and restart.

In Pose Mode, select the bones you want to control. Open **BoneCraft → Rigging → Add Rig Handles** or **Pose → Add Rig Handles**.

| Button | Result |
| --- | --- |
| **Add FK Handle** | Adds a rotation handle to each selected bone and selects the new handles. Existing FK pairs are skipped. |
| **Add IK Handle** | Selects a movable target at the tip. Press **G** to move it. IK starts active without a switch. |
| **Add IK/FK Handles** | Adds missing FK controls, reuses existing BoneCraft FK handles and selects a switch. Start in FK. Click **IK** or slide the switch to IK, then move the target. |

For IK, select consecutive bones to control exactly that span. Selecting only the last bone includes its immediate parent. Check the two names and bone count displayed below the buttons. On the test arm use **Bone.003** through **Bone.006** for the claw hub. The quick buttons respect supported joint limits, use rigid links and add a bend guide for freely rotating two-bone chains. Choose **IK/FK Creator** for custom target placement, stretch or other advanced options.

Use **Remove IK Handle** for target-only IK. For the combined mode, **Remove IK/FK** leaves the FK handles in place. Use **Remove FK Controls** to remove those too. If you have animated the controls, use **Bake Rig** first.

See the [rigging guide](../../../../bonecraft/docs/manual/en/07-mechanisms.md#add-rig-handles) for more options.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `BoneCraft-BFA-9.14.0.zip` | 1,374,272 | `40d6516fffa2090ccf455357ab008ba0a126e1c9f31b20122c94abe927470c8d` |

# Independent parallel environments

[Home](../../../README.md) · [Setup](CLEAN_INSTALL.md) · [Collaborator setup](COLLABORATION.md)

Allocate one independent AVD data directory, baseline, emulator serial, Appium server/systemPort and output directory per experiment. Create and verify each baseline on that server. A shared ADB daemon routes by explicit serial; a read-only controlled-content service can be shared. Separate model endpoints/processes are needed for independently provisioned inference.

The following is an example allocation, not the maintainer's deployment:

| Job | Emulator console port / serial | Appium | systemPort | Model port example |
| --- | --- | --- | --- | --- |
| 1 | 5554 / emulator-5554 | 4723 | 8210 | 8001 |
| 2 | 5556 / emulator-5556 | 4725 | 8211 | 8002 |
| 3 | 5558 / emulator-5558 | 4727 | 8212 | 8003 |
| 4 | 5560 / emulator-5560 | 4729 | 8213 | 8004 |
| 5 | 5562 / emulator-5562 | 4731 | 8214 | 8005 |
| 6 | 5564 / emulator-5564 | 4733 | 8215 | 8006 |
| 7 | 5566 / emulator-5566 | 4735 | 8216 | 8007 |
| 8 | 5568 / emulator-5568 | 4737 | 8217 | 8008 |

Reserve available ports and GPU memory before starting services. Do not start two jobs against the same live AVD or device. Stop an emulator before copying its data to create another AVD; source and target need distinct registration, data paths and baseline identities.

Use `APPIUM_PORT`, `APPIUM_SYSTEM_PORT` and `APPIUM_DEVICE_UDID` with `scripts/start_appium.sh`; every trial still explicitly selects `--device`, `--appium-url` and its own baseline. Give each job a fresh results directory and a tmux session. Use `tail -F` on redirected output or monitor `report.md`/`summary.json`; do not restart a quiet model request merely to refresh the display.

Maintain identical task definitions, app versions, profile contracts, budget and explicit experimental switches across comparisons. Verify full business state on each newly built environment; an online ADB/Appium service alone does not establish alignment. Each trial restores its own baseline and prepares task-owned data through the normal lifecycle. Keep error outcomes and evidence local and distinguish model, provider, preparation, device and scoring failures.

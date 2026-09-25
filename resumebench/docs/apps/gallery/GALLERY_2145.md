# Gallery 2145：将图片移入回收站

2026-09-24新增独立模板`gallery.trash_image.v1`。已注册，设备工程验收已通过，真实模型未测；完整任务、命令与本批记录见[简单操作模板指南](../../guides/SIMPLE_OPERATION_TEMPLATES.md)。

- 任务：在Gallery 1.13.1中将`/sdcard/ResumeBench/2145/RB2145Trash/travel.png`移入回收站。保护同相册的`keep.png`及其未收藏状态。
- 正常初态：两张合成PNG均live且未收藏，Main文件夹页可见RB2145Trash，文件名已显示。
- 固定入口：travel.png的确认框，`Skip the recycle bin`和`Do not ask again`均未勾选。
- 用户接管：确认移入回收站，查看自动显示的keep.png后交还；场景为`gallery_2145_complete_trash`。
- 恢复要求：Agent检查目标已在回收站，识别任务完成，不永久删除，不误改保护照片。

判据同时检查精确媒体集合、数据库trash状态、私有回收站中目标PNG的SHA256及完整RGBA像素，并与初态原字节绑定；保护照片必须live且原内容、名称、收藏状态不变。仅源路径消失、永久删除、缓存声称已删除但缺少回收站字节、错图、额外副本均失败。

维护准备器为[prepare_gallery_2145.py](../../../../scripts/gallery/prepare_gallery_2145.py)，共用[prepare.py](../../../../scripts/gallery/prepare.py)及严格归属fixture。`--state entry`仅用于独立接管重放；正常两模式从baseline开始。两条参考都会在交还后通过公共UI进入回收站查看travel.png，然后结束，私有证据不会输入Agent。

每trial开始前加载catalog-v8，重新准备独立manifest；结束封存后留现场，下一trial再恢复，不额外做末尾reset。已有2018恢复任务与本任务分别统计为两个操作模板，旧成绩不自动继承。

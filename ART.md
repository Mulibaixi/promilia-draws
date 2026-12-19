# 图鉴素材

## 公开分发

美术版提供 33 张原创星徽，其中 12 张角色星徽使用六边形中心，21 张灵子星徽使用菱形中心。图标由 generate_art.py 用 Pillow 几何绘制，遵循仓库 MIT 许可。它们是图鉴识别标记，不代表官方形象。轻量版省略星徽。

运行 `python generate_art.py` 在 `build/art/portraits/` 生成 PNG。公开美术包只从这里选取图鉴键对应的图片，嵌入程序。自备图片放在程序旁的 `portraits/`。两个版本均可使用自备图片替换，文件名为图鉴数字 ID 加 .png 或 .webp，PNG 优先。图片缺失或无法解码时回退到文字卡片。源码运行时也识别 dist/portraits/。

## 个人素材的许可边界

此前本机个人包的 12 张五星角色头像和 21 张五星灵子图像来自用户提供的 [星原档案室](https://promilia.wiki/) 本地媒体与保存的历史页附件。角色图鉴由本机国服资料的 hero 详情 image.sha256 匹配，源千代使用历史页附件 tex_icon_hero_m_104001.png。灵子图鉴使用 soulessence 详情 image 或 soulCover 对应的本机图片。

游戏名称、立绘、标识及游戏资源权利归各自权利人，未确认第三方再分发许可。项目 MIT 许可不涵盖这些素材。请勿打包本机 dist/portraits/ 或个人自备的第三方图片。

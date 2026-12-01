# Fornax · 存在必要性

> **天炉座（Fornax）**——JADES-GS-z14-0：红移 z ≈ 14.3，2024 年发现，在 MoM-z14 之前一直是最远星系纪录保持者。

## 同系列

| 仓库 | 工具 | 名字来源 |
| --- | --- | --- |
| [Sextans](https://github.com/0000000042/Sextans) | AI 视觉工作站 | 六分仪座 · MoM-z14 |
| **Fornax**（本仓库） | 存在必要性 | 天炉座 · JADES-GS-z14-0 |
| [UrsaMajor](https://github.com/0000000042/UrsaMajor) | AI 图像鉴别器 | 大熊座 · GN-z11 |
| [Cetus](https://github.com/0000000042/Cetus) | AI 识别框工具 | 鲸鱼座 · Earendel |

## 一键部署（Windows 10 / 11，64 位）

**不需要装 Python，不需要管理员权限，不需要懂电脑。**

1. 打开 [Releases 页面](https://github.com/0000000042/Fornax/releases/latest)，下载 **`Install-Fornax.bat`**（或者在本仓库直接下载 `一键部署.bat`）。
2. 双击它。黑色窗口会自动下载、解压、在桌面建快捷方式，然后打开程序。第一次约需下载 230 MB。程序在本机开一个网页（127.0.0.1），浏览器会自动打开；结果在桌面快捷方式「Fornax 存在必要性 输出」里。
3. 以后从桌面的快捷方式打开。

- 下载断了：再双击一次，已下载的文件会跳过，断点续传。
- 想更新/修复：同样再双击一次。
- 想卸载：删掉 `%USERPROFILE%\DFY\Fornax` 文件夹和桌面快捷方式即可，没有写注册表。
- Windows 提示“已保护你的电脑”：点“更多信息”→“仍要运行”（脚本没有数字签名；内容就在本仓库，可以先打开看）。

## 授权

本仓库代码以 **GNU AGPL-3.0** 发布（见 [LICENSE](LICENSE)），因为它分发并依赖 Ultralytics YOLO11n（AGPL-3.0）。数据与模型的授权见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)：

- `app/data/eloundou_2023_occ_level.csv`：来自 openai/GPTs-are-GPTs，MIT（© 2024 OpenAI），许可证全文附在 THIRD_PARTY_NOTICES 中。
- `app/data/frey_osborne_2013.csv`：从 Frey & Osborne (2013) 论文附录表格提取的数值（职业名、SOC 编码、概率），注明出处使用；**论文 PDF 本身不随仓库分发**，请到牛津马丁学院官网下载。
- `models/clip_vitb32_visual_int8.onnx`：OpenAI CLIP ViT-B/32 视觉塔，int8 量化，MIT。

## 使用限制

**有法律约束力的：**
1. 商用或作为网络服务提供：必须按 AGPL-3.0 公开完整源代码，或向 Ultralytics 购买 YOLO 企业授权（https://www.ultralytics.com/license）。
2. 再分发保留 LICENSE 与 THIRD_PARTY_NOTICES（含 OpenAI MIT 版权声明）。

> 下面的“使用须知”不是在开源许可证之外附加的法律条款（AGPL/Apache 都不允许再加限制），而是作者对使用方式的明确要求和免责说明；**真正有法律约束力的限制**单独列在前面。

**使用须知（请务必读完）：**
- **这是一件艺术作品，不是评估工具。** “存在必要性”只是“1 − 被自动化替代的概率”的改名；职业是 CLIP 根据衣着和场景猜的，等同于机器的刻板印象。
- **不得** 用于招聘、裁员、绩效、信贷、保险、移民、执法、监控，或任何对真实个人作出决定、评价、排序的场景。
- 不要把带有真实可识别人物的结果公开发布并配上“这个人没有存在必要”之类的解读；拍摄和展示他人照片请取得同意，并遵守当地肖像权与个人信息保护法律（如欧盟 GDPR）。
- 两套数据库都是美国职业体系、2013/2023 年的估计，口径互相矛盾，不代表任何人的真实价值。
- 软件按“现状”提供，没有任何担保。

## 从源码运行

```powershell
git clone https://github.com/0000000042/Fornax.git
cd Fornax
# 运行环境与模型（runtime.zip、models\）在 Release 的 Fornax-win64.zip 里；或者：
python -m pip install numpy onnxruntime pillow
python app\main.py                       # 浏览器界面
python app\main.py --input 照片文件夹 --output 结果文件夹   # 命令行
```

依赖（发布包实际使用）：Python 3.12.8 嵌入版、numpy 2.5.5、onnxruntime 1.32.0、Pillow 13.0.0、protobuf 7.36.2、flatbuffers 25.12.19、packaging 26.4、coloredlogs 15.0.1、humanfriendly 10.0、pyreadline3 3.5.6、msvc-runtime 14.51（见 `tools/requirements-windows.txt`；`tools/build_runtime.sh` 可以在 Linux 上重建 Windows 运行环境）。

---

以下为原始说明：

## 存在必要性 v1.0.0

人工神明计划的子项目。把照片交给机器：先判断画面里有没有人，再猜这个人是做什么的，最后按两套学术数据库给出这个人的“存在必要性”。

## 使用

1. 双击 **启动 存在必要性.bat**。第一次运行会把 `runtime.zip` 解压成 `runtime\`，约需一分钟，以后直接启动。
2. 浏览器会自动打开本地页面（地址是 `http://127.0.0.1:8765/` 一类）。程序不联网，图片不会上传，所有计算都在这台电脑上完成。
3. 把照片拖进左上角，或在“整个文件夹批处理”里粘贴文件夹路径后点“开始审判”。
4. 结果保存在本文件夹的 `输出\`：
   - `xxx_必要性.jpg`：带 HUD 的图
   - `xxx_必要性.json`：完整推理记录（每个框的坐标、置信度、职业前三名、两套分数、模型版本、阈值、时间）
   - `汇总.csv`：每张图一行，Excel 可直接打开
5. 关闭黑色命令行窗口即退出。

命令行批处理（不开浏览器）：

```
runtime\python\python.exe app\main.py --input "D:\照片\捷运早高峰" --output "D:\结果"
```

## 推理链

每一步都是统计猜测，全部写入 JSON：

1. **YOLO11n**（COCO 80 类）检测 person 和其他物体。没人的画面直接输出 `person: 0.00`，必要性“不适用”。
2. **CLIP ViT-B/32** 对整张画面判定场景（38 类：32 种职业 + 通勤、行人、购物、旅客、读者、空场景）。
3. CLIP 再对每个 person 的裁剪图判定职业，与场景概率按 7:3 合成，取最高的一类。
4. 按职业编码查表：
   - **N_FO = 1 − P**，P 为 Frey & Osborne (2013) 的“计算机化概率”，702 个美国职业，2010 SOC 编码。
   - **N_GPT = 1 − β**，β 为 Eloundou et al. (2023) 中由 GPT-4 评定的 LLM 暴露度（E1 + 0.5·E2），923 个 O*NET 职业。
   - 通勤、逛街、旅行、阅读等非劳动状态，机器无法指派职业，改用全部职业的算术平均值（FO 平均 P = 0.536，GPT 平均 β = 0.345；未按就业人数加权）。

两套分数口径不同，经常互相矛盾：Frey & Osborne 认为流水线和收银等体力重复劳动最容易被替代，Eloundou 认为文职和信息处理最容易被 LLM 替代。两个数并排显示，不合成为一个数。

## 已知局限

- 职业是 CLIP 根据衣着、动作和场景猜的，等同于机器的刻板印象；远处的小人物裁剪图分辨率低，判定更依赖场景。
- 两套数据库都是美国职业体系。欧洲 ISCO-08 体系的 ILO 2025 生成式 AI 暴露指数未接入。
- “必要性”只是“1 − 被替代概率”的改名，原论文没有这个概念，是作品的命名。
- YOLO11 为 AGPL-3.0 授权；作品商用需向 Ultralytics 申请企业授权。CLIP 权重为 OpenAI 发布、MIT 授权。

## 文件

| 路径 | 内容 |
| --- | --- |
| `启动 存在必要性.bat` | 启动器 |
| `runtime.zip`（在 Release 里） | Windows 运行环境：Python 3.12.8 嵌入版 + numpy、onnxruntime、Pillow 及 VC++ 运行库 |
| `app\main.py` | 入口与本地网页服务 |
| `app\necessity\engine.py` | 检测、分类、查表、HUD 绘制 |
| `app\necessity\occupations.py` | 38 个类别、CLIP 提示词、职业编码对照 |
| `app\web\index.html` | 界面（复古未来 × Windows XP） |
| `app\data\frey_osborne_2013.csv` | 从论文附录 PDF 提取的 702 行 |
| `app\data\eloundou_2023_occ_level.csv` | openai/GPTs-are-GPTs 仓库原始数据 |
| `app\data\text_embeds.npy`、`text_classes.json` | 预计算的 CLIP 文本向量 |
| `models\`（在 Release 里） | `yolo11n.onnx`、`clip_vitb32_visual_int8.onnx` |
| `deps\` | 所有依赖的原始安装包（不在仓库中，见 tools/requirements-windows.txt） |
| `tools\` | 重新导出模型、重建运行环境的脚本 |

修改 `occupations.py` 里的类别或提示词后，需要重新生成文本向量（和模型）。导出用的依赖（torch、open_clip_torch、ultralytics、onnx 等，约 1 GB）单独列在 `tools\requirements-export.txt`，建议装在单独的虚拟环境里：

```powershell
python -m venv .venv-export
.venv-export\Scripts\python -m pip install -r tools\requirements-export.txt
.venv-export\Scripts\python tools\build_assets.py
```

## 数据来源

- Frey, C. B., & Osborne, M. A. (2013). *The Future of Employment: How Susceptible Are Jobs to Computerisation?* Oxford Martin School. https://www.oxfordmartin.ox.ac.uk/downloads/academic/The_Future_of_Employment.pdf
- Eloundou, T., Manning, S., Mishkin, P., & Rock, D. (2023). *GPTs are GPTs.* arXiv:2303.10130. 数据：https://github.com/openai/GPTs-are-GPTs
- Ultralytics YOLO11：https://github.com/ultralytics/ultralytics
- OpenCLIP / OpenAI CLIP ViT-B/32：https://github.com/mlfoundations/open_clip

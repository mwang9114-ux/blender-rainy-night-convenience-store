# Rainy Night Convenience Store Street Corner (Blender 4.x)

雨夜便利店街角写实场景（第一人称视角）——基于 **Blender 4.x (`bpy`)** 的全流程、物理可解释、模块化的程序化场景构建工程。

本仓库严格遵循建筑构造逻辑、物理材质优先级、分层克制夜景灯光、多层防 z-fighting 街道地面、真折射玻璃与完整便利店室内建模、无规律独立灯光故障、风速倾角雨雪氛围与**先锁相机轨迹再按视锥分配细节**的生产规范，并内置自动化几何/着色器/曝光审计脚本。

---

## 渲染预览 (Cycles + AgX)

| 第一人称主镜头 · 竖招牌点亮 (Frame 24) | 独立故障瞬间 · 竖招牌随机熄灭 (Frame 11) |
| :---: | :---: |
| ![Hero FPV Render](renders/hero_fpv_frame024.png) | ![Flicker Off Render](renders/fpv_flicker_off_frame011.png) |

| 完整城市街区融合总览 (邻店卷帘门 / 红绿灯 / 架空线 / 行道树) | 第一人称步行推进镜头 (Frame 110) |
| :---: | :---: |
| ![Street Block Overview](renders/street_block_overview.png) | ![Approach FPV Render](renders/fpv_approach_frame110.png) |

| 真玻璃折射内透与完整便利店室内特写 | 侧墙错落/翘边/残缺年代海报与补光特写 |
| :---: | :---: |
| ![Interior Glass Closeup](renders/closeup_interior_glass.png) | ![Posters Wall Closeup](renders/closeup_posters_wall.png) |

> **声音与实时漫游提示**：`.blend` 文件已内嵌打包立体声雨夜声场与同步招牌电流声（[`audio/rainy_night_ambience.wav`](audio/rainy_night_ambience.wav)）及连续下落的风倾角雨丝动画；在 Blender 中按 **`空格键`** 即可同步播放雨声、动态雨丝与无规律灯光闪烁，将渲染引擎切换为 **`EEVEE`** 并按 **`Shift + ~`** 即可使用 `W/A/S/D` + 鼠标流畅第一人称逛街。

---

## 核心技术规范与实现对照

### 1. 先锁相机运动轨迹与逐帧视锥裁剪 ([`src/frustum.py`](src/frustum.py))
- **先锁相机**：第一人称视高 `1.65 m`，`24 mm` 广角镜头，包含自然步行步态微起伏与横摆（`Frame 1 ~ 120`, `24 fps`）。
- **逐帧视锥求解**：对每一帧精确计算 6 个世界空间视锥平面，结合地面湿面镜像反射检测与背面法线剔除 (`outward_normal`)，仅在镜头可见范围内投入精细建模与材质细节，不可见的北/东背面墙体自动裁剪并跳过窗套/空调外机等细节加工。
- 每次构建自动输出 [`build_reports/frustum_report.json`](build_reports/frustum_report.json)。

### 2. 真实世界建筑构造 ([`src/architecture.py`](src/architecture.py))
- **柱—梁—板承重逻辑**：建立标准钢筋混凝土柱网（前立面 3 跨 × 3.80 m，侧立面 2 跨 × 4.20 m，`440 × 440 mm` 承重柱、连续楼板 `180 mm` 与外挑腰线/檐口梁）。
- **立面分层与尺度区分**：
  - **底层商业（高 `3.80 m`）**：大尺度落地玻璃橱窗、自动感应双开玻璃门（金属门头机箱、不锈钢拉手、防踢板、抬高 `40 mm` 室内防水门槛）、深灰哑光石材干挂柱面、`520 mm` 外凸花岗岩勒脚、钢支架外挑雨棚与门头灯箱。
  - **上层住宅（2F / 3F 各 `2.90 m`）**：真实 `240 × 60 mm` 住宅外墙面砖、严格同层同高且上下垂直对齐的凹陷窗洞（`0.24 m` 墙厚真进深）、外挑有厚度的混凝土窗台（`80 mm` 厚、外挑 `75 mm`）、混凝土窗套、凹陷推拉铝合金窗框、空调外机与钢支架。
- **非平板屋顶构造**：完整女儿墙（高 `1.05 m`）+ 外挑压顶（`压顶`）、出屋面楼梯间、钢架架空不锈钢屋顶水箱、暖通排风帽/冷机、屋顶雨水斗与贯穿整栋建筑外墙并带金属管箍的 PVC 雨水落水管。
- **城市街区连续性**：外围配置非自发光暗调邻接建筑与远景楼群剪影，融入薄雾自然衰减。

### 3. 物理优先材质与真玻璃/完整便利店室内 ([`src/materials.py`](src/materials.py), [`src/store_interior.py`](src/store_interior.py))
- **物理优先、尺度真实第一，老旧脏污叠加第二**：所有程序化纹理均基于对象真实米制尺度（`0.30 × 0.30 m` 人行道砖、`0.24 × 0.06 m` 住宅瓷砖、`0.60 × 0.40 m` 底层石材、`0.60 × 0.60 m` 室内瓷砖、`8~12 mm` 沥青骨料、方向性金属微划痕），雨水湿润与脏污水痕作为次级调制层叠加在物理基底之上。
- **真玻璃 (`IOR = 1.52`)**：店面 `12 mm` 钢化玻璃与住宅 `8 mm` 窗玻璃均采用真实折射+菲涅尔反射+竖向雨痕法线着色器，绝不用不透明色块冒充。
- **完整便利店室内**：透过透明玻璃完整呈现室内瓷砖地面、吊顶格栅与 6 组双管荧光灯具、3 排双面超市货架与端头架、靠窗杂志架、4 门玻璃立式冷饮柜、L 型收银台（双屏 POS 机、热敏打印机、关东煮/蒸包保温玻璃柜、咖啡机、背墙点单灯箱牌）以及 **900+ 件独立 UV 映射的货架商品**（饮料瓶、易拉罐、零食盒、方便面杯、牛奶盒等）。

### 4. 可读年代广告海报与招牌——零穿模零入墙 ([`src/texture_generator.py`](src/texture_generator.py), [`src/signage_posters.py`](src/signage_posters.py))
- 使用 Pillow + Noto CJK 黑体/宋体动态生成高分辨率真实中文纹理：
  - 主门头灯箱（`24H 全天营业 · 晚风便利店 / NIGHT BREEZE 24H CONVENIENCE STORE`，含板缝、老化灯管局部发暗与顶边雨水污渍）
  - 侧挂竖招牌（`24H 晚风便利店 · 热饮烟酒`，带钢制墙面支架）
  - 6 款年代感街头海报/小广告（关东煮热食、深夜现磨咖啡、房东直租、24H 专业开锁、诚聘夜班收银员、老街坊干洗店），包含褪色、泛黄覆膜老化、折痕、水渍与真实 Alpha 不规则撕裂缺角。
- **严格零穿模与翘边**：所有海报采用细分网格并保证全部顶点位于墙面外侧 `>= 4.0 mm`（叠加海报逐层外移 `+3.0 mm` 杜绝 z-fighting），高低错落、角度微偏、部分相互覆盖，翘边角严格沿法线向外弯曲，经自动化脚本逐顶点审计通过。

### 5. 克制分层夜景灯光与无规律独立故障 ([`src/lighting_atmosphere.py`](src/lighting_atmosphere.py))
- **照亮而非炫目**：采用 Cycles + `AgX` 色调映射，无炫目糊光晕。
- **五层光源体系**：
  1. **多云无星夜空天光托底**（绝无星点，冷灰蓝城市云层漫反射托底防死黑）
  2. **街灯主照明**（3300K 暖色钠灯/老式路灯照亮湿滑斑马线与路缘，侧巷壁灯局部勾勒海报翘边）
  3. **店内受控荧光灯与冷饮柜灯带**（偏亮且高光不死白，货架与商品纹理清晰）
  4. **住宅窗内极弱内透光**（深藏窗内窗帘后方的 2700K 极低瓦数点光，如忘关的夜灯）
  5. **招牌灯箱局部带色**（克制发光强度，文字清晰可读）
- **无规律、彼此独立的灯光故障**：基于非齐次马尔可夫/重尾泊松突发状态机，使用独立随机种子分别驱动门头灯箱电压微降、侧挂竖招牌不规则熄灭与爆闪、以及店内前排灯管镇流器偶发闪烁，经自相关与互相关检验确认无周期性、不可预测且彼此独立。

### 6. 多层街道地面与多尺度硬阈值磨损斑马线 ([`src/street_ground.py`](src/street_ground.py))
- **严格 1.5 mm 层间高差（防 z-fighting 且不露缝）**：
  - Layer 0 (`Z = 0.0000 m`)：沥青基层
  - Layer 1 (`Z = +0.0015 m`)：热熔斑马线与停止线漆面
  - Layer 2 (`Z = +0.0030 m`)：透明反射积水薄膜（真实 `IOR = 1.333` 菲涅尔透明水膜 + 雨滴涟漪法线，底色清晰透出，掠射角映出便利店倒影）
  - Layer 3 (`Z = 0.000 ~ 0.150 m`)：独立倒角花岗岩路缘石、转角弧形缘石与铸铁雨水篦子
  - Layer 4 (`Z = +0.1500 m`)：`0.30 × 0.30 m` 人行道铺装 + 凸起盲道砖
  - Layer 5 (`Z = +0.1515 m`)：人行道薄积水膜
- **斑马线多尺度磨损 + 硬阈值切分**：融合宏观区域性轮迹褪色（`~3 m`）、中观边缘剥落缺口（`~25 cm`）、微观 Voronoi 裂纹污渍（`~3 cm`），通过 `Math (GREATER_THAN)` 硬阈值节点切分，拒绝线性软渐变拉伸。

### 7. 雨夜氛围
- **带风速倾角的透视雨丝**：按统一风速向量（倾斜约 `20°`）在近、中、远三个视锥深度层生成透视变化雨丝。
- **地面溅射水花**：仅分布在湿润积水、斑马线与人行道表面。
- **空气薄雾**：低密度前向散射薄雾体使远景自然衰减，无死黑也无发白雾墙。

---

## 目录结构

```text
.
├── build_scene.py                   # 主入口：纹理生成 -> 锁相机算视锥 -> 建模 -> 审计 -> 导出 .blend -> 可选渲染
├── config.py                        # 全局米制建筑尺寸、地面高程、相机轨迹、灯光预算与风雨参数
├── src/
│   ├── texture_generator.py         # Pillow + Noto CJK 高清招牌、年代海报、菜单牌与商品标签图集生成器
│   ├── frustum.py                   # 相机轨迹锁定与逐帧视锥+反射+背面裁剪分析器
│   ├── materials.py                 # Blender 4.x 物理 PBR 材质库（真玻璃、透明积水、硬阈值斑马线等）
│   ├── street_ground.py             # 6 层防 z-fighting 街道、斑马线、积水、路缘石与人行道构建
│   ├── architecture.py              # 承重柱梁板框架、分层立面、对齐窗洞、屋顶设施与远景街区
│   ├── store_interior.py            # 便利店全室内（货架、900+商品、冷饮柜、收银台、灯管、地板）
│   ├── signage_posters.py           # 门头灯箱、侧挂竖招牌与零穿模翘边分层海报
│   ├── lighting_atmosphere.py       # 五层克制灯光、无星云夜空、无规律独立故障曲线、风雨与薄雾
│   └── audit.py                     # 几何高差、海报零穿模、真玻璃、窗对齐、无周期故障与曝光直方图审计
├── textures/                        # 自动生成的招牌、年代海报与商品贴图
├── renders/                         # Cycles + AgX 渲染验证图
├── build_reports/                   # 自动化审计报告 (audit_report.json) 与视锥裁剪报告 (frustum_report.json)
└── rainy_night_convenience_store.blend  # 打包全部贴图、可直接用 Blender 4.0+ 打开的完整场景文件
```

---

## 快速运行

### 环境依赖
- **Blender 4.0+**（已在 Blender 4.0.2 headless 下完整验证）
- 如需重新生成中文招牌/海报贴图：Python 3 + `Pillow` + `numpy` + 中文字体（如 `fonts-noto-cjk`）

### 构建 `.blend` 场景并执行全部物理审计
```bash
blender -b --python build_scene.py
```

### 构建并执行 Cycles 渲染验证
```bash
blender -b --python build_scene.py -- --render --closeups --samples 96 --res-scale 100
```

### 单独重新生成招牌与年代海报贴图
```bash
python3 src/texture_generator.py
```

---

## 自动化物理审计指标

运行 `build_scene.py` 后，[`build_reports/audit_report.json`](build_reports/audit_report.json) 会记录以下全部量化检查项：
- `ground_layer_offsets`：沥青→斑马线 `1.5 mm`、斑马线→道路积水 `1.5 mm`、人行道→人行道积水 `1.5 mm`
- `poster_zero_wall_penetration`：全部 11 张海报逐顶点检测，最小离墙净距 `>= 4.0 mm`（零穿模/零入墙）
- `true_glass_and_water`：全部 36 块窗玻璃/柜门为真实折射玻璃 (`IOR 1.52`)，全部积水为透明反射水膜 (`IOR 1.333`)
- `window_floor_alignment`：2F / 3F 同层窗台高程标准差 `0.0 mm`，上下垂直对齐
- `crosswalk_multiscale_hard_threshold`：验证三尺度程序噪声与 `GREATER_THAN` 硬阈值切分节点
- `store_interior_completeness`：验证室内 946 件独立商品、货架、收银台与冷饮柜完整存在
- `non_periodic_independent_light_faults`：自相关与互相关检验确认三组故障灯无周期性且彼此独立
- `render_audit_hero`：主视角渲染图曝光直方图审计，验证无大面积死黑且无高光过曝

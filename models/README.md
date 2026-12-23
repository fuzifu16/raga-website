# 3D 模型文件放置说明

产品详情页的「3D 模型」页签读取本目录下的 `.glb` 文件。
**模型文件不存在时，3D 页签会自动隐藏**，页面不会出现空白或报错。

---

## 一、文件放哪里

把机械同事导出的 `.glb` 文件直接放进本目录（`models/`）。

当前产品数据（`js/products-data.js`）已按下表约定好路径：

| 文件名 | 对应产品 | 涉及产品 ID |
|---|---|---|
| `ra-multi-turn.glb` | RA 多回转系列 | ra10 / ra40 / ra100 / ra35 / ra3 |
| `rl-quarter-turn.glb` | RL / RJ 角行程系列 | rl / rlm / rl100 / rl150 / rjm / rj |
| `rq-linear.glb` | RQ 直行程系列 | rq3 / rq060 / rqm3 / rq150 / rqml06 / rqml12 / rqml54 |
| `gearbox.glb` | RGW / RIB 减速箱 | gear / rib |
| `accessory-valve.glb` | 配套阀门 | fen / ra-fen / rl-fen |

> 如果某个系列暂时没有模型，**不放文件即可**，该系列的 3D 页签会自动不显示。

---

## 二、怎么从 SolidWorks 导出 .glb

### 方法 A：SolidWorks 直接导出（推荐）

1. 打开零件或装配体（`.sldprt` / `.sldasm`）
2. 菜单：**工具 → Export → glTF 2.0 (\*.glb/\*.gltf)**
3. 在导出设置窗口中：
   - **File type**：选 `Binary (\*.glb)` — 单文件，含贴图，无需额外资源
   - **Output folder**：直接选本项目的 `models/` 目录
   - **Include drawings / Annotations**：不用勾
   - **Flatten assembly / Export as one file**：装配体建议勾上
4. 文件名按上表命名，保存

### 方法 B：用在线转换工具（没有 SolidWorks 导出权限时）

1. 打开 <https://gltf.report/> 或 <https://www.chemdetails.com/3d-viewer.html>
2. 上传 `.step` / `.stp` / `.igs` 文件
3. 导出 GLB（Binary）后改名放入 `models/`

---

## 三、导出时的注意事项

| 项目 | 建议 | 原因 |
|---|---|---|
| 格式 | **必须 `.glb`** | `.gltf` 还需要配套 `.bin`/贴图文件，麻烦 |
| 单位 | 毫米（mm） | SolidWorks 默认即可 |
| 贴图 | 勾选 Embed / Embed Textures | 贴图不丢失，且只传一个文件 |
| 面数 | 尽量 **< 20 万面** | 超过则首屏加载慢 |
| 体积 | 尽量 **< 5 MB** | 太大影响打开速度 |
| 坐标 | 不必处理 | 页面已自动居中、自动适配视角 |
| 颜色 | 建议保留模型本体颜色 | 不用另外配置材质 |

**关于压缩**：如果模型导出后超过 5MB，可以用 <https://gltf.report/> 的 "Optimize" 功能做 Draco 压缩。
但注意：启用 Draco 后需要额外放置解码器文件，**首次建议先不压缩**，确认能正常显示后再优化。

---

## 四、验证是否成功

1. 把 `.glb` 放进 `models/`
2. 本地起服务：项目根目录执行
   ```bash
   python -m http.server 8899
   ```
3. 浏览器打开 `http://127.0.0.1:8899/product-detail.html?id=ra10`
4. 应该看到「产品图片 / 3D 模型」两个页签，点「3D 模型」即可拖动旋转

若看不到 3D 页签，说明：
- 文件名与上表不一致（路径大小写要完全一致）
- 文件没放在 `models/` 目录
- 文件实际是 `.gltf` 而非 `.glb`

---

## 五、后续维护

新增一个系列的 3D 模型时：
1. 把 `.glb` 放入 `models/`
2. 在 `js/products-data.js` 中给该产品加一行：
   ```js
   model3d: "models/你的文件名.glb",
   ```
3. 提交并部署

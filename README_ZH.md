<p align="center">
  <img src="assets/logo.png" width="128" alt="Deckify Logo">
</p>

<h1 align="center">Deckify</h1>

<p align="center">Steam Deck 上的 Spotify 音乐管理插件，基于 <a href="https://github.com/SteamDeckHomebrew/decky-loader">Decky Loader</a> 构建。</p>

<p align="center"><a href="README.md">English</a> | 中文 | <a href="README_JP.md">日本語</a></p>

## 功能

- **Spotify Connect** — 使 Steam Deck 成为 Spotify Connect 设备，由 [librespot](https://github.com/librespot-org/librespot) 或 Spotify 官方的 [Soloist](https://developer.spotify.com/documentation/soloist) 播放
- **播放控制** — 在快捷访问面板中控制播放/暂停、上一首、下一首、音量
- **设备管理** — 查看并在 Spotify Connect 设备之间切换播放
- **自定义设备名称** — 设置 Spotify Connect 显示名称，或使用系统主机名
- **Web 仪表盘** — 在 Steam 浏览器中同屏显示当前歌曲、完整曲库和 Spotify 搜索
- **OAuth (PKCE)** — 通过二维码安全登录 Spotify，无需额外服务器

## 截图

| 快捷访问面板 | 播放控制 |
|:--:|:--:|
| ![Plugin Panel](assets/deckyInit.jpg) | ![Now Playing](assets/deckypanel.jpg) |

| 二维码登录 | 仪表盘曲库 |
|:--:|:--:|
| ![QR Login](assets/deckyQRcode.jpg) | ![Library](assets/dashboard-library.jpg) |

| Web 仪表盘 |
|:--:|
| ![Dashboard](assets/dashboard.jpg) |

## 安装 / 更新

需要在 Steam Deck 上预先安装 [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader)。

```bash
curl -fsSL https://deckify.advinn.co/install.sh | sh
```

同一命令也可将现有安装更新至[最新发布版本](https://github.com/adv-inn/Deckify/releases/latest)，并保留配置和登录信息。

## 卸载

移除插件并保留配置和数据，方便重新安装：

```bash
curl -fsSL https://deckify.advinn.co/uninstall.sh | sh
```

如需同时删除登录信息、配置、缓存、证书和日志（含旧版存储位置），可选择添加 `--purge`：

```bash
curl -fsSL https://deckify.advinn.co/uninstall.sh | sh -s -- --purge
```

插件已移除后，仍可使用 `--purge` 清理本机 Deckify 数据。两种卸载模式执行时都会短暂停止并重新启动 Decky Loader。

## 没有声音或不断跳歌

对越来越多的账户，Spotify 已不再向 librespot 提供音乐，表现为歌曲没有声音，或一首接一首地跳过。更新 librespot 或调整设置都无法解决。Deckify 会停止跳歌并给出提示，你可以改用 Spotify 官方播放器 Soloist：

1. 在 Deckify 的提示下方选择 **Set up Soloist**，也可以随时在 **This device → Player** 中选择 **Soloist**，然后扫描二维码。
2. 通过手机页面上的链接生成 Soloist API key（需要 Spotify Premium），粘贴到页面中并保存。该 key 仅供你本人使用，只保存在你的 Deck 上。
3. Deckify 随后会从 Spotify 下载 Soloist。提示还差一步时，在同一 Wi-Fi 下打开手机上的 Spotify，播放任意歌曲，点击设备按钮并选择你的 Deck。

每个 Soloist 版本的有效期为 90 天，到期后 Deckify 会自动下载新版本。如需换回，在 **Player** 中选择 **librespot**。

## 设备名称

在 Deckify 的 **This device → Device name** 中填写 Spotify Connect 显示名称，点击 **Save device name** 保存。如果 Spotify Connect 已开启，点击 **Restart Spotify Connect** 应用更改。留空并保存则使用系统主机名。

## Spotify 账户设置

每位用户需要在 [developer.spotify.com](https://developer.spotify.com) 注册一个 Spotify App：

1. 创建新应用，填写以下信息：
   - **App name:** `Deckify`
   - **App description:** `Deckify`
   - **Redirect URI：**在 Deckify 中选择 **Connect Spotify** 并扫描二维码，复制页面上显示的完整地址（主机名为小写 `steamdeck` 时，地址为 `https://steamdeck.local:39281/callback`）
   - 勾选 **Web API**

   ![Create App](assets/createApp.png)

2. 复制 **Client ID**，粘贴到同一页面中
3. 扫描二维码时，浏览器可能会显示证书安全警告——这是正常现象（本地 HTTPS 使用自签名证书），点击继续访问即可
4. Redirect URI 必须完全一致，包括主机名大小写。即使你没有修改主机名，也请以登录页面显示的地址为准。
5. 在最后一页选择 **Connect your Deck** 并允许连接，之后你的 Deck 就能播放音乐，并出现在 Spotify 的设备列表中。如果想稍后再做，在 Deckify 中选择 **Connect this device** 并扫描二维码即可。这一步手机可以使用任何网络。

## 开发

### 环境要求

- Node.js 20.19+（20.x，与 CI 一致）、22.13+（22.x）或 24+
- pnpm v9
- Python 3.11+，用于运行后端测试

### 构建

```bash
pnpm i
pnpm run build    # 构建插件前端 + 仪表盘
```

### 检查

```bash
python -m unittest discover -s tests -v
pnpm run typecheck
pnpm run lint
```

卸载测试使用模拟的特权命令，不会删除已安装的插件或其数据。

### 部署到 Steam Deck

```bash
./deploy.sh               # 使用 .vscode/settings.json 默认配置
./deploy.sh --build        # 部署前先构建
./deploy.sh deck@10.0.0.5  # 指定目标地址
```

## 致谢

- [librespot](https://github.com/librespot-org/librespot) (MIT) — 开源 Spotify 客户端库
- [Archivo](https://github.com/Omnibus-Type/Archivo) (OFL-1.1) — 仪表盘字体
- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) — Steam Deck 插件框架
- [@decky/ui](https://github.com/SteamDeckHomebrew/decky-frontend-lib) — Steam 原生 React 组件库

## 许可证

GPL-3.0

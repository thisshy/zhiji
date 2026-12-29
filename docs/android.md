# 知己 · 安卓客户端

[回到首页](../README.md) · [Windows 安装](windows.md) · [手机访问](guide.md#在手机上打开)

## 从旧版更新

直接安装同一签名的新版 APK，保留原有的连接方式、设备选择和独立连接授权。桌面程序和 APK 分别更新。使用 3.6.1 客户端连接已升级到 3.6.1 的电脑后，底部会出现「科研」。连接旧版电脑时，仍可使用原有的聊天与回顾。

「今天」可接着上次的话题聊，或通过「今日简报」打开待办和待读论文。长文可在「科研」里查看。点「看原文」用手机浏览器打开论文，点「导出 Markdown」用系统文件选择器保存周报。

随手记、待办和设置都直接写入当前连接的电脑。待办提醒在这台电脑上弹出。电脑暂停时仍可查看和导出已有内容。取材目录和服务器配置只在电脑端管理。

## 手机正在使用 Clash 等 VPN

**保留现有 VPN，手机上的 Tailscale 可以关着。** 知己通过 [tsnet](https://tailscale.com/docs/features/tsnet) 在应用内连接两台电脑。它在你的 Tailscale 账号中是一个单独的设备，只为知己发请求，不接管其他应用的流量。

1. 电脑升级到知己 3.4.0 或以上，保持 Tailscale 在线，在「我的 → 手机访问」启用[指定手机](guide.md#在手机上打开)。
2. 在安卓 9 及以上的手机安装 APK，打开知己，点「使用独立连接 → 去浏览器登录」。如果已经在首页，先点顶部的电脑名称。用与电脑相同的 Tailscale 账号授权新设备，完成后返回知己。如果网络启用了设备审批，还需要在 Tailscale 中批准。
3. 在电脑「我的 → 手机访问 → 安卓独立连接」点「刷新设备」，核对手机显示的 `zhiji-android-xxxxxxxx`，确认相符后点「允许」。每台电脑各确认一次。应用会记住连接方式和上次选择的电脑。

登录后仍然连不上时，先核对电脑是否在线，确认 Tailscale 的访问规则允许新设备访问该电脑的 TCP 18418 端口。若其他 VPN 影响连接，且它支持按应用排除，可以让「知己」单独直连，再重新连接。手机上的其他应用可以继续用原来的 VPN。

需要撤销时，在相应电脑的「我的 → 手机访问」点「解除授权」。关闭手机访问也会解除该电脑对独立连接的授权。丢失手机时还应从 Tailscale 移除独立设备。卸载或清除应用数据后，重新登录并授权新设备。

## 也可以直接用手机 Tailscale

手机已按原来的方式连接 Tailscale 并获得电脑授权时，打开知己即可。独立连接用户可以点顶部电脑名称，选择「改用手机 Tailscale」。手机网页保留[固定链接](guide.md#在手机上打开)的方式。

界面随 APK 安装，使用安卓系统 WebView 显示。聊天、搜索、分析和历史记录都在所选电脑上处理，电脑需要在线且知己后台仍在运行。电脑暂停时可以看已有内容，恢复运行后才能聊天。**切换只更换连接，电脑上的记录不会自动同步。**

系统返回键可以关弹窗、返回今天。点「成长 → 回顾 → 导出 HTML」可以用安卓文件选择器保存回顾。断线后可重新连接、打开 Tailscale 或改连另一台电脑。

## 构建自己的安装包

准备 Python 3.11 以上、Node.js 22.12 以上、JDK 21、Android SDK Platform 36、Build Tools 36.0.0、Android NDK r30 和 Go 1.27.4 以上。设置 `JAVA_HOME`、`ANDROID_HOME` 和 `ANDROID_NDK_HOME`，确保 `go` 在 PATH 中。在项目根目录打开 PowerShell，首次构建时执行以下命令。

```powershell
npm.cmd ci --prefix web
$signing = Join-Path $HOME '.zhiji-signing'
$secret = Read-Host '设置签名密码并妥善保存' -AsSecureString
$env:ZHIJI_STORE_PASS = [Net.NetworkCredential]::new('', $secret).Password
try {
    python -X utf8 scripts/build_android.py --config ../config.json --default desktop `
        --keystore "$signing/zhiji.p12" --new-key --out "$HOME/知己.apk"
} finally {
    Remove-Item Env:ZHIJI_STORE_PASS
}
```

- `--config` 指向 Windows 的本地配置文件。构建程序按 `device` 区分本机和对端，使用 `mobile_host` 和 `peer_url`。配置中有 `mobile_peer` 时也会用它检查原有的手机 VPN 连接。只有一台电脑时可以省略 `--default`，有两台可选 `desktop` 或 `laptop`。
- 也可用 `--desktop <台式机的 Tailscale IPv4>` 和 / 或 `--laptop <笔记本的 Tailscale IPv4>` 替换 `--config`。仅允许 Tailscale 地址段，端口固定为 18418。手机仍须在每台电脑上单独获得授权。
- **保管好签名文件和密码。** 后续构建去掉 `--new-key`，沿用同一把密钥。发布新版本时递增 [AndroidManifest.xml](../android/AndroidManifest.xml) 中的 `versionCode`。更新前端界面或变更服务器地址后需要重新打包安装。
- 安装包包含配置的 Tailscale 私网地址。请勿公开上传个人 APK、签名文件或本机配置。APK 不包含聊天数据库、Codex 凭据或手机授权密钥。独立连接的登录状态保存在应用私有目录，不参与安卓系统备份或双机同步。应用会在本机保留设备选择、外观偏好和普通草稿，手动导出的文件由你保管。
- 默认面向 `arm64-v8a` 手机，带完整连接功能的 x86 模拟器可用 `--abi x86_64`。
- 只需测试界面时用 `--emulator` 替换设备参数，单独使用测试签名。测试包的应用 ID 带 `.demo`，仅访问模拟器回环端口 18418 和 18419，可用 `adb reverse` 连接两个演示服务。

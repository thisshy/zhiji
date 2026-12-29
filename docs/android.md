# 知己 · 安卓客户端

[回到首页](../README.md) · [Windows 安装](windows.md) · [手机访问](guide.md#在手机上打开)

## 装好以后

1. 在要连接的电脑上运行知己，按[手机访问](guide.md#在手机上打开)授权自己的 Tailscale 手机节点。
2. 用安卓手机打开自己构建的 `知己.apk`，按系统提示安装。支持 Android 9 及以上，请保持 Android System WebView 更新。
3. 手机连上 Tailscale，再点桌面的「知己」。不用输入网址或配对码。点顶部的电脑名称切换台式机和笔记本，应用会记住这次选择。

界面随 APK 安装，使用安卓系统 WebView 显示。聊天、搜索、分析和历史记录都在所选电脑上处理，电脑需要在线且知己后台仍在运行。电脑暂停时可以看已有内容，恢复运行后才能聊天。**切换只更换连接，电脑上的记录不会自动同步。**

系统返回键可以关弹窗、返回今天。点「成长 → 回顾 → 导出 HTML」可以用安卓文件选择器保存回顾。断线后可重新连接、打开 Tailscale 或改连另一台电脑。

## 构建自己的安装包

需要 Python 3.11 以上、Node.js 22.12 以上、JDK 21、Android SDK Platform 36 和 Build Tools 36.0.0。设置 `JAVA_HOME` 和 `ANDROID_HOME`。在项目根目录打开 PowerShell，首次构建时执行以下命令。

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

- `--config` 指向 Windows 的本地配置文件。构建程序按 `device` 区分本机和对端，使用 `mobile_host` 和 `peer_url`。只有一台电脑时可以省略 `--default`，有两台可选 `desktop` 或 `laptop`。
- 也可用 `--desktop <台式机的 Tailscale IPv4>` 和 / 或 `--laptop <笔记本的 Tailscale IPv4>` 替换 `--config`。仅允许 Tailscale 地址段，端口固定为 18418。手机仍须在每台电脑上单独获得授权。
- **保管好签名文件和密码。** 后续构建去掉 `--new-key`，沿用同一把密钥。发布新版本时递增 [AndroidManifest.xml](../android/AndroidManifest.xml) 中的 `versionCode`。更新前端界面或变更服务器地址后需要重新打包安装。
- 安装包包含电脑的私网地址。请勿公开上传个人 APK、签名文件或本机配置。APK 不包含聊天数据库、Codex 凭据或手机授权密钥。应用会在本机保留设备选择、外观偏好和普通草稿，手动导出的文件由你保管。
- 模拟器测试时用 `--emulator` 替换设备参数，单独使用测试签名。测试包的应用 ID 带 `.demo`，仅访问模拟器回环端口 18418 和 18419，可用 `adb reverse` 连接两个演示服务。

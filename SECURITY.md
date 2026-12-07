# 安全政策

## 维护范围

安全报告以本仓库默认分支 `android12-5.10-lts` 为基准，覆盖合入该分支的内核改动、OPlus 适配，以及本仓库维护的构建和 AnyKernel3 打包流程。报告旧提交或 Actions 产物的问题时，请注明对应的提交和构建记录。外部厂商固件和模块中的问题请向对应厂商报告。

## 报告安全问题

本仓库目前尚未启用 GitHub 私密漏洞报告，也没有公布专用安全邮箱。如果你已有维护者的私下联系方式，请通过该渠道提交。请勿在公开的 Pull Request、评论或讨论中贴出未修复漏洞的细节、凭据或含个人信息的日志。

如果问题同样影响上游，请使用对应项目的报告渠道。

- **Linux 内核**：[Linux kernel 安全问题报告指南](https://docs.kernel.org/process/security-bugs.html)
- **Android 或 Android Common Kernel**：[Android 安全漏洞报告入口](https://source.android.com/docs/security/overview/updates-resources#report-issues)

## 报告内容

- 受影响的分支、提交 SHA 或 Actions 运行链接。若涉及产物完整性，请提供产物名称和 SHA-256。
- 受影响的设备、系统版本、内核版本和相关配置。
- 观察到的行为、影响范围、触发条件，以及便于定位的脱敏日志。请注明问题是否也出现在上游或厂商原版固件中。

## 处理与披露

维护者收到报告后，会先确认影响范围及问题归属。需要上游协作时，会与对应维护方协调修复和披露。请在修复可用前通过私下渠道沟通公开时间。修复进入默认分支后，可用对应的修复提交或新的 Actions 运行记录确认更新。

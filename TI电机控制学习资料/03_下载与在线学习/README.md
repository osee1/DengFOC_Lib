# 完整 SDK、培训与社区入口

核对日期：2026-12-03。本页是离线保存的中文入口说明；点击外部链接、观看视频和浏览社区仍需要联网。

## 先分清这几个名字

| 名称 | 它是什么 | 对现在的你有什么用 |
|---|---|---|
| C2000 | TI 的实时控制 MCU 系列 | 理解 TI 示例使用的平台，与 ESP32 是不同硬件 |
| C2000Ware | 基础驱动、外设示例、库和开发资料 | 学 ADC、PWM 等；本目录保存的源码摘录来自它 |
| C2000Ware MotorControl SDK | 面向电机控制的解决方案、库、实验工程和文档 | 以后在受支持的 C2000 板卡上做完整 FOC 实验 |
| CCS（Code Composer Studio） | TI 开发环境 | 编译、下载和调试 C2000 工程时使用 |
| InstaSPIN-FOC | TI 的电机控制方案，包含估算、参数识别等能力 | 先看 SPRUHJ1 的介绍，之后核对芯片及 SDK 的支持情况 |
| MotorWare / controlSUITE | 旧文档常见的软件框架和示例来源 | 帮助理解旧资料目录；不等于当前最新 MotorControl SDK |

## 完整软件包：已核实的版本和下载状态

| 软件包 | 核对到的官网版本 | 发布日期 | Windows 安装器官网标注大小 | 本地状态 |
|---|---|---|---|---|
| [C2000Ware](https://www.ti.com/tool/C2000WARE) | 26.02.00.00.LTS | 2026-09-30 | 327032 K | 未下载完整安装器；已保存 11 个公开源码、配置和许可文件 |
| [C2000Ware MotorControl SDK](https://www.ti.com/tool/C2000WARE-MOTORCONTROL-SDK) | 6.00.00.00 | 2026-03-31 | 572825 K | 未下载完整安装器；已保存入门指南与 Universal Lab PDF |

这两个安装器的官网页面均标有 **Requires export approval**。本次没有完成账号登录及出口审批，也没有取得完整安装器。公开的 C2000Ware GitHub 源码摘录不替代 MotorControl SDK。

以后需要安装时：

1. 打开上表对应的官方工具页，在 Downloads 中选择操作系统及版本。
2. 按官网提示登录 TI 账号并完成要求的审批，再下载官方安装器。
3. 查看该版本的 Release Notes，核对 CCS、编译器、芯片及评估板支持情况。2019/2022 年的快速入门 PDF 不能替代当前版本兼容性说明。
4. 参照 [SPRUJ26 第 3.3 节](../01_官方文档/SPRUJ26_Universal_Motor_Control_Lab.pdf) 导入 Universal Lab。指南中的示例目录是 `solutions/universal_motorcontrol_lab`，实际路径以安装版本为准。

可用的补充入口：

- [C2000Ware 当前发布说明](https://software-dl.ti.com/C2000/c2000_apps_public_sw/c2000ware/26_02_00_00/release_notes.html)：本次可访问。
- [C2000Ware 官方 GitHub 仓库](https://github.com/TexasInstruments/c2000ware-core-sdk)：公开源码；本地摘录已锁定版本。
- [MotorWare 官方页面](https://www.ti.com/tool/MOTORWARE)：查阅传统 InstaSPIN 相关资料，不能默认适用于最新器件。

MotorControl SDK 6.00.00.00 页面所挂的 Release Notes 链接本次返回 404，软件清单链接返回 403；这些错误页面没有保存成资料。如果以后需要对应版本，优先从工具主页重新进入。

## 培训：先看电机和驱动器基础

已核实可访问的官方系列：

**[Precision labs series: Introduction to motor drivers](https://www.ti.com/en-us/design-development/educational-resources/video/series/precision-labs/ti-precision-labs-introduction-to-motor-drivers)**

该页面列出了两节入门视频：

| 视频 | 时长约 | 先理解什么 |
|---|---|---|
| Introduction to motor drivers | 3 分 12 秒 | 电机驱动器在系统中的作用 |
| Motor types | 8 分 59 秒 | 常见电机类型以及为什么控制方式不同 |

这是一组基础视频，不是完整的无感 FOC 课程。后续在 TI 官网搜索 `C2000 motor control training`、`sensorless FOC PMSM`、`InstaSPIN`。

[中文地区的同系列入口](https://www.ti.com.cn/zh-cn/design-development/educational-resources/video/series/precision-labs/ti-precision-labs-introduction-to-motor-drivers)由 TI 英文页面提供；本次自动访问返回 403，因此未验证其中视频的中文配音或字幕情况。

**没有下载视频本体，也没有把网页保存成可离线播放的课程。** 当前离线学习材料是本目录的 PDF、源码及中文导读。

## 官网专题和社区

| 入口 | 用途 | 本次核对状态 |
|---|---|---|
| [TI 主站](https://www.ti.com/) | 按文档编号或完整英文标题搜索 | 可访问 |
| [Motor drivers](https://www.ti.com/motor-drivers/overview.html) | 电机驱动器专题、技术文章和培训入口 | 可访问 |
| [Industrial 应用入口](https://www.ti.com/en-us/applications/industrial) | 按工业应用查找电机相关方案 | 可访问；旧 Motor Drives 路径已被重定向到此类入口 |
| [TI 中文 E2E 社区](https://e2echina.ti.com/) | 中文问题、经验和调试讨论 | 自动访问返回 403，仅保存官方入口 |
| [TI 英文 E2E 社区](https://e2e.ti.com/) | 英文方案细节、SDK 和器件问题 | 自动访问返回 403，仅保存官方入口 |
| [英文 C2000 论坛](https://e2e.ti.com/support/microcontrollers/c2000-microcontrollers-group/c2000/f/c2000-microcontrollers-forum) | 聚焦 C2000 开发和电机控制 | 自动访问返回 403，仅保存官方入口 |

403 表示这次自动请求未获访问，不能据此断定正常浏览器也不能打开。本地没有保存社区帖子正文。

旧的 `/instaspin-foc`、`/instaspin-motion` 入口本次返回失效状态；查 InstaSPIN 时优先用本地 SPRUHJ1、MotorWare 页面及 MotorControl SDK 页面，不依赖旧导航路径。

## 可以直接复制的搜索词

| 想找什么 | 建议搜索词 |
|---|---|
| 当前带编码器 FOC 的基础 | `SPRABQ2` 或 `Sensored Field Oriented Control of 3-Phase Permanent Magnet Synchronous Motors` |
| 无感 FOC 和 SMO | `SPRABQ3 sensorless FOC PMSM sliding mode observer` |
| InstaSPIN 用户手册 | `SPRUHJ1 InstaSPIN FOC MOTION User Guide` |
| 新一些的完整实验说明 | `SPRUJ26 Universal Motor Control Lab` |
| 电流采样与 PWM 配合 | `C2000 ePWM ADC SOC motor current sampling` |
| 无感启动问题 | `sensorless FOC startup low speed SMO FAST` |
| 查中文问答 | `site:e2echina.ti.com C2000 无感 FOC` |
| 查英文问答 | `site:e2e.ti.com C2000 sensorless FOC` |

检索结果先核对器件型号、板卡、软件版本和文档日期；同一个问题在旧 MotorWare 和新 MotorControl SDK 中，接口及目录可能不同。

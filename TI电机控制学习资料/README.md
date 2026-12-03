# TI 电机控制学习资料：从 DengFOC 到无感 FOC

整理日期：2026-12-03。适合正在学习 DengFOC 第七、八、九章的初学者。PDF 和源码来自 TI 官方；本 README 是中文学习导读，不是 TI 官方译文。

**第一次打开，先读 [SPRABQ2 有感 FOC](01_官方文档/SPRABQ2_Sensored_FOC_PMSM.pdf) 的第 4～10 页，再对照 DengFOC 第八章。暂时不用安装 SDK，也不用从头读完 591 页的 InstaSPIN 手册。**

## 先纠正一个容易搜错的编号

- **SPRABQ2 = Sensored FOC，有位置传感器的 FOC。** 与当前使用 AS5600 编码器的 DengFOC 更接近。
- **SPRABQ3 = Sensorless FOC，无机械位置传感器的 FOC。** 这是原资料清单想找的无感入门文档。
- **SPRUHJ1 = InstaSPIN-FOC / InstaSPIN-MOTION 用户指南。** 介绍 TI 的完整方案，包括 FAST 估算器；它和 SPRABQ3 的 SMO 不是同一种实现。

两篇应用报告都保留下来了，按“先有感、再无感”学习更容易理解。

## 这个目录里有什么

```text
TI电机控制学习资料/
├── README.md                 ← 从这里开始
├── 01_官方文档/              ← 6 份可离线阅读的 TI 原版 PDF
├── 02_源码参考/
│   ├── README.md             ← ADC、PWM、PI/PID 代码阅读提示
│   └── c2000ware-core-sdk/   ← 11 个官方源码、配置和许可文件
├── 03_下载与在线学习/
│   └── README.md             ← 完整 SDK、培训、社区和搜索方法
└── 资料来源与校验.json        ← 原始 URL、版本、文件大小及 SHA-256
```

PDF 和已保存的源码可以离线读。完整 SDK 安装包、培训视频及社区内容没有离线收录；入口和获取状态见 [下载与在线学习](03_下载与在线学习/README.md)。

## 官方 PDF 清单

下表版本是本次 TI 通用文档入口实际返回的版本。文档修订日期与软件发布版本是两回事；旧日期不代表下载失败。

| 本地文件 / 官方英文标题 | 版本、页数 | 你用它学什么 | 官方入口 |
|---|---|---|---|
| [SPRABQ2：Sensored Field Oriented Control of 3-Phase Permanent Magnet Synchronous Motors](01_官方文档/SPRABQ2_Sensored_FOC_PMSM.pdf) | 2013-07，35 页 | 编码器反馈、坐标变换、电流环和分阶段验证 | [TI PDF](https://www.ti.com/lit/pdf/sprabq2) |
| [SPRABQ3：Sensorless Field Oriented Control of 3-Phase Permanent Magnet Synchronous Motors](01_官方文档/SPRABQ3_Sensorless_FOC_PMSM.pdf) | 2013-07，43 页 | 用 SMO 估算转子角度和速度 | [TI PDF](https://www.ti.com/lit/pdf/sprabq3) |
| [SPRUHJ1：InstaSPIN-FOC and InstaSPIN-MOTION User’s Guide](01_官方文档/SPRUHJ1_InstaSPIN_FOC_MOTION_Users_Guide.pdf) | SPRUHJ1I，Rev. I，2021-10，591 页 | FAST、参数识别、采样配置和完整控制方案 | [TI PDF](https://www.ti.com/lit/pdf/spruhj1) |
| [SPRUIO7：C2000Ware MotorControl SDK](01_官方文档/SPRUIO7_MotorControl_SDK_Getting_Started.pdf) | Getting Started Guide，SPRUIO7A，2022-10，6 页 | MotorControl SDK 的目录和开发入口 | [TI PDF](https://www.ti.com/lit/pdf/spruio7) |
| [SPRUI46：C2000Ware Quick Start Guide](01_官方文档/SPRUI46_C2000Ware_Getting_Started.pdf) | SPRUI46D，2019-12，5 页 | C2000Ware 基础软件包是什么 | [TI PDF](https://www.ti.com/lit/pdf/sprui46) |
| [SPRUJ26：Motor Control SDK Universal Project and Lab](01_官方文档/SPRUJ26_Universal_Motor_Control_Lab.pdf) | SPRUJ26A，2024-04，121 页 | 较新的 FOC、FAST/eSMO 结构和 Universal Lab 实验流程 | [TI PDF](https://www.ti.com/lit/pdf/spruj26) |

## 新手阅读顺序

页码按当前 PDF 页内印刷页码查找；若阅读器跳转不一致，用英文标题搜索。

### 第一步：先把有感 FOC 的信号流看明白

读 **SPRABQ2 第 4～10 页**，重点是 `Field Oriented Control` 和 `The Basic Scheme for the FOC`。

先能解释这两条链，就达到了这一阶段的目标：

```text
测量反馈：相电流 Ia、Ib → Clarke → Iα、Iβ → Park（电角度）→ Id、Iq
控制输出：目标电流 − 实际电流 → 电流 PI → Ud、Uq → 逆变换 / 调制 → PWM
```

Clarke/Park 处理测量电流；逆变换处理电压指令。速度误差由速度控制器处理，不直接放进 Clarke/Park。

### 第二步：回到你现在的 DengFOC 第八章

按下面的源码对照表读一遍。先搞清楚“ADC 为什么能得到安培”和“电流误差为什么能得到 Uq”，再进入观测器。

| TI 文档中的模块 | DengFOC 第八章对应位置 | 阅读时回答的问题 |
|---|---|---|
| ADC、偏置和电流比例换算 | [InlineCurrent.cpp](<../【手把手教些FOC算法】系列课程代码/第八章a+b 电流力矩闭环/1 DengFOC库V0.3+实例/DengFOC_Lib_Lesson8_Current_Sense/InlineCurrent.cpp>)：`calibrateOffsets()`、`getPhaseCurrents()` | 原始 ADC 数值如何换成 A？为什么减零偏？ |
| Clarke / Park | [DengFOC.cpp](<../【手把手教些FOC算法】系列课程代码/第八章a+b 电流力矩闭环/1 DengFOC库V0.3+实例/DengFOC_Lib_Lesson8_Current_Sense/DengFOC.cpp>)：`cal_Iq_Id()` | 为什么两相电流加上电角度，可以计算 Iq？ |
| 电流反馈滤波 | 同上：`DFOC_M0_Current()`、`M0_Curr_Flt` | 滤波发生在 Iq 反馈上，怎样影响响应？ |
| 电流控制器 | 同上：`DFOC_M0_setTorque()`、`current_loop_M0` | 目标 Iq 减去反馈 Iq，输出为什么作为电压？ |
| 电压输出和 PWM | 同上：底层 `setTorque()`、`setPwm()` | Uq 如何分配到三个桥臂？ |

对照时记住当前教学代码的范围：

- 第八章的 `DFOC_M0_setTorque(Target)` 接收目标 **Iq，单位 A**；底层 `setTorque(Uq, angle_el)` 接收 **电压 V、电角度 rad**。
- 第八章只把 Iq 接入电流闭环，Id 的计算被注释，输出采用 Ud = 0。**Ud = 0 不等于实际 Id 必然为 0**，它还不是完整的 d/q 双电流环。
- 第八章保留的速度函数仍直接输出 Uq；到第九章才把速度控制接到电流控制前面。
- `M0_Curr_Flt = LowPassFilter(0.05)` 的实际时间常数是 **50 ms**，源码注释写的“5 ms”有误。滤波参数是例程设置，不能直接当通用电流环推荐值。

### 第三步：理解速度环与电流环串联及分阶段调试

读 **SPRUJ26 第 5～16 页**的 FOC/无感控制概述，再选读第 **46 页**起的 `Lab Software Implementation` 和第 **60 页**起的 `Build Levels`。

建立下面的关系：

```text
速度目标 − 速度反馈 → 速度 PI → Iq 目标
Iq 目标 − Iq 反馈   → 电流 PI → Uq
```

“分阶段调试”是先分别验证 PWM、采样、坐标变换和反馈，再逐步闭合控制环。第一次阅读只理解每级验证什么，暂不照着 TI 板卡步骤上电实验。

### 第四步：再看无感 FOC 多出来的部分

读 **SPRABQ3 第 9～12 页**的结构和观测器，之后再看第 **30 页**的 SMO 调试、第 **38 页**关于滤波与角度延迟的说明。

| 有感方案 | 无感方案 |
|---|---|
| 编码器测得转子位置，再换算电角度 | 利用电流、电压及电机模型，估算转子电角度和速度 |
| DengFOC 当前使用 AS5600 | SPRABQ3 使用 SMO；InstaSPIN 使用 FAST 等配套技术 |

**无感主要是省掉机械位置/速度传感器，仍然需要电气测量。** 依靠反电动势的观测器在零速和很低速度下会遇到信号不足的问题，因此启动、切换和低速运行要单独学习。

你刚学的一阶低通滤波在这里也会出现：它能抑制波动，同时引入延迟；在估算角度的链路中，延迟还可能变成角度误差。

### 第五步：把 InstaSPIN 手册当查阅工具

打开 **SPRUHJ1I**，建议先看这些位置：

- **第 21～28 页**：InstaSPIN-FOC、FAST 的整体作用及低速限制。
- **第 211 页起，第 4 章 `User Parameters (user.h)`**：哪些参数需要根据电机和硬件设置。
- **第 231 页起，第 5 章 `Managing Motor Signals`**：电流、电压采样及量程配置。

这份手册以传统 InstaSPIN/MotorWare 平台为主，涉及特定 C2000 芯片及 ROM 固件。FAST 不是一段可以直接复制到任意 MCU 的公开源码。新项目选型和支持范围以当前 SDK 及目标芯片文档为准。

## 常用英文词：遇到时先查这里

| 英文 / 缩写 | 中文理解 |
|---|---|
| PMSM | 永磁同步电机 |
| FOC | 磁场定向控制，通过旋转坐标系控制电流 |
| Sensored / Sensorless | 有机械位置反馈 / 估算位置反馈 |
| Clarke / Park | 三相到 αβ / αβ 到 dq 的坐标变换 |
| Id / Iq | d 轴 / q 轴电流；单位通常为 A，部分 TI 实现使用标幺值 |
| Ud、Uq / Vd、Vq | d 轴 / q 轴电压指令；注意 V 与标幺值的区别 |
| PI / PID | 比例积分 / 比例积分微分控制器 |
| ADC / Offset | 模数转换 / 零电流偏置 |
| PWM / SVPWM（SVM） | 脉宽调制 / 空间矢量脉宽调制 |
| SMO / eSMO | 滑模观测器 / 增强型滑模观测器 |
| PLL | 锁相环，用于跟踪相位等信号 |
| FAST | Flux、Angle、Speed、Torque：磁链、角度、速度、转矩估算 |
| per-unit（pu） | 标幺值：用实际量除以基准量，不能直接当 A、V 或 rad/s |
| CCS / SDK / EVM | TI 开发环境 / 软件开发包 / 硬件评估板 |

## 平台范围与资料出处

SPRABQ2、SPRABQ3 使用较早的 TMS320F2803x、HVDMC R1.1 和 controlSUITE/DMC 示例。算法结构可以对照学习，但其中包含高压套件实验；板卡接线、量程、上电方法不能套用到当前 ESP32/DengFOC 硬件。

本地 [官方代码摘录](02_源码参考/README.md) 来自 C2000Ware，不是可直接在 ESP32 编译的程序，也不是完整 MotorControl SDK。源码保留了原始版权及许可头；不同组件许可不同，特别是 DCL 的 TI 器件使用限制。

全部第三方原文件的来源、固定版本和 SHA-256 见 [资料来源与校验.json](资料来源与校验.json)。需要核对某个文件时，可在本目录用 PowerShell 执行：

```powershell
Get-FileHash -Algorithm SHA256 './01_官方文档/SPRABQ3_Sensorless_FOC_PMSM.pdf'
```

SDK 获取、官方培训视频、中文/英文社区和搜索关键词集中放在 [下载与在线学习](03_下载与在线学习/README.md)。

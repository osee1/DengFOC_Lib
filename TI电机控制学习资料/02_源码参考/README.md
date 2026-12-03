# TI 官方代码阅读参考

这里保存的是 TI 官方 C2000Ware 的少量原始文件，供你理解 ADC、PWM 和 PI/PID。文件没有翻译或改写，中文说明放在本页，便于与上游核对。

**这是代码阅读摘录，不是完整 SDK，也不是能独立编译的电机控制工程。** 配套 `.syscfg` 和 `.projectspec` 文件也已保存，但板级文件、驱动库、编译器等依赖仍需完整 SDK。

## 固定来源

- 官方仓库：[TexasInstruments/c2000ware-core-sdk](https://github.com/TexasInstruments/c2000ware-core-sdk)。
- 发布标签：`REL_C2000Ware_v26.02.00.00.LTS`。
- 固定提交：[`699b8c6aa190cf7430a36bdcf7f5b1ea2e928063`](https://github.com/TexasInstruments/c2000ware-core-sdk/tree/699b8c6aa190cf7430a36bdcf7f5b1ea2e928063)。
- 保存方式：通过 GitHub 官方文件接口取得原始字节，保留上游目录结构、版权头及许可文件。
- 文件 URL、字节数和校验值见 [总清单](../资料来源与校验.json)。

## 建议只按这个顺序看

### 1. PWM 怎样触发 ADC 采样

打开 [adc_ex2_soc_epwm.c](c2000ware-core-sdk/driverlib/f28004x/examples/adc/adc_ex2_soc_epwm.c)。

它展示 ePWM 事件触发 ADC，帮助你理解“采样应发生在什么时刻”。先看 `main()`、`initEPWM()` 和保存结果的 `adcA1ISR()`；ADC 的触发源和中断配置还在同目录 `.syscfg` 中，不必一次读懂所有 TI 驱动 API。

与 DengFOC 对照：第八章 `getPhaseCurrents()` 使用 `analogRead()` 读电流；这里展示的定时触发机制，是进一步学习电流采样与 PWM 配合的基础。

**此示例本身没有完成电机相电流的零偏校准与安培换算，也没有实现 FOC 电流闭环。** 看懂 ADC 示例之后，再回看 DengFOC 的采样电阻、运放增益和 `offset_ia`。

同目录下的 `.syscfg` 是配置文件，`CCS/adc_ex2_soc_epwm.projectspec` 是 CCS 工程描述。

### 2. PWM 的计数和比较值怎样决定输出

打开 [epwm_ex2_updown_aq.c](c2000ware-core-sdk/driverlib/f28004x/examples/epwm/epwm_ex2_updown_aq.c)。

重点看增减计数、比较值，以及比较事件对输出电平的作用。它使用多个 ePWM 模块演示输出变化；`updateCompare()` 改变 CMPA/CMPB 比较值，主要调整占空比，不要把原注释中的“frequency”直接理解成这里在改变 PWM 频率。

与 DengFOC 对照：`ledcWrite()` 接收占空比计数值；TI 的 ePWM API 则让你看到更底层的计数、比较和事件设置。

**这个示例不是三相逆变器驱动或 SVPWM 的完整实现。** 电机驱动还涉及互补输出、死区、故障保护和采样配合，不能直接把这个演示当成电机上电程序。

### 3. TI 的 PI/PID 如何组织状态和参数

打开 [DCLF32.h](c2000ware-core-sdk/libraries/control/DCL/c28/include/DCLF32.h)，先搜索 `DCL_PI`、`DCL_runPI_C3`（并联 PI），再比较 `DCL_runPI_C2`（串联 PI）。之后再看 `DCL_PID`、`DCL_runPID_C2`。

`DCL_runPI_C3` 中，`rk - yk` 是误差，`i10` 保存积分状态，`Umin/Umax` 限制输出，`i6` 根据输出是否饱和控制后续积分。先对照你已经熟悉的 `pid.cpp`，找出这些共同环节。

不要直接套用两套代码中的 Kp、Ki 数字：DengFOC 会计算 `Ts`，这里的函数没有实时读取时钟，Ki 是离散控制参数；两种 PI 结构的参数定义也有差异。输入输出是否采用标幺值，同样需要检查。

配套保存了 [DCL.h](c2000ware-core-sdk/libraries/control/DCL/c28/include/DCL.h) 和 [DCLC28.h](c2000ware-core-sdk/libraries/control/DCL/c28/include/DCLC28.h)。完整控制库还有其他文件，本目录不提供全部构建依赖。

## 许可和适用平台

| 文件类型 | 原文件所示许可 | 阅读和使用边界 |
|---|---|---|
| ADC / ePWM 的 C 示例 | BSD-3-Clause | 保留原始许可和版权；外设 API 面向对应 C2000 器件 |
| DCL 控制库头文件 | TI Limited License | 原文限定相关源码及衍生物用于 TI Devices；不能作为直接复制到 ESP32 的代码来源 |
| 工程配置及其他文件 | 以各文件和软件清单为准 | 不统一假定为 BSD 或本仓库的 GPL |

官方 [LICENSE.md](c2000ware-core-sdk/LICENSE.md) 指向 [软件清单 docs/manifest.html](c2000ware-core-sdk/docs/manifest.html)，两者都完整保留。该清单描述的是上游完整 SDK，不能把其中列出的全部组件当成本目录已经下载的内容。

要阅读完整电机控制实验，请回到 [SPRUJ26](../01_官方文档/SPRUJ26_Universal_Motor_Control_Lab.pdf)；要获取完整 SDK，请看 [下载说明](../03_下载与在线学习/README.md)。

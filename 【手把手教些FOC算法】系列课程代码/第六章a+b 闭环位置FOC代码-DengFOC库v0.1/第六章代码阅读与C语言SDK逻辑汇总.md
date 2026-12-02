# 第六章：闭环位置 FOC 代码阅读与 C 语言 SDK 逻辑汇总

本文对应本目录中的单文件版和 DengFOC 库 v0.1 版。代码使用 ESP32 Arduino 平台，下面按通用 C SDK 的外设配置和程序执行逻辑解释。

两套源码均已添加配套中文注释。代码里的 `【文档 4.2】` 等标记对应本文章节，文件顶部说明了阅读入口。查找代码时优先搜索函数名，避免新增注释导致行号变化。

本章主线：**读取电机位置 → 计算位置误差 → 生成 q 轴电压 → 输出三相 PWM → 再次测量位置。**

这一版是位置比例控制配合电压输出，没有电流采样和电流闭环。库中的 `setTorque()` 接收的是电压指令，不能理解成已经精确控制了实际转矩。

## 1. 文件阅读顺序

| 顺序 | 文件 | 阅读目的 |
| --- | --- | --- |
| ① | [单文件版 .ino](<2 单文件实现闭环代码（6b课程前半部分）/DengFOC_Lib_Lesson6_CloseLoop_Pos.ino>) | 初始化、主循环、FOC 计算放在一起，先理解完整执行过程 |
| ② | [AS5600.cpp](<2 单文件实现闭环代码（6b课程前半部分）/AS5600.cpp>) | 理解 I²C 读编码器、角度换算、多圈计数 |
| ③ | [库版 DengFOC.cpp](<1 DengFOC库V0.1+实例（6b课程后半部分）/DengFOC.cpp>) | 看前面的逻辑如何拆成库函数 |
| ④ | [库版 .ino](<1 DengFOC库V0.1+实例（6b课程后半部分）/DengFOC_Lib_Lesson6_CloseLoop_Pos.ino>) | 回看应用层如何调用库 |

单文件版内部不要从第一行逐句往下读，先看入口和主循环，再追函数。

```mermaid
flowchart TD
    A["① setup<br/>初始化与转子对齐"] --> B["② loop<br/>位置闭环的核心表达式"]
    B --> C["③ AS5600.cpp：getAngle<br/>反馈角度如何得到"]
    C --> D["④ _electricalAngle<br/>机械角怎样换成电角度"]
    D --> E["⑤ setPhaseVoltage<br/>Uq 怎样变成三相电压"]
    E --> F["⑥ setPwm<br/>电压怎样变成 PWM"]
    F --> G["⑦ serialReceiveUserCommand<br/>串口怎样更新目标位置"]
    G --> H["⑧ 回看库版本<br/>对应初始化、对齐和电压输出函数"]
```

如果阅读器不支持 Mermaid，可按下面的文字路线阅读：

`setup → loop → getAngle → _electricalAngle → setPhaseVoltage → setPwm → serialReceiveUserCommand → 库版`

文档和源码注释的对应索引：

| 文档章节 | 搜索函数或标记 | 在代码旁重点看什么 |
| --- | --- | --- |
| 第 2、3 节 | `setup`、`loop`、`DFOC_Vbus`、`DFOC_alignSensor` | 初始化顺序、主循环、启动对齐 |
| 第 4.1 节 | `setPwm`、`ledcSetup`、`ledcAttachPin` | PWM 定时器、引脚路由、占空比写入 |
| 第 4.2 节 | `BeginSensor`、`readTwoBytes`、`getRawAngle`、`getAngle_Without_track` | I²C 事务、寄存器地址、原始计数转弧度 |
| 第 4.3 节 | `getAngle`、`DFOC_M0_Angle` | 跨圈判断、历史状态、连续角 |
| 第 4.4 节 | `serialReceiveUserCommand`、`serial_motor_target` | UART 缓冲区、换行分帧、数字解析 |
| 第 5 节 | `loop` 中的 `Kp` 和位置控制表达式 | 目标角、方向、单位和电压限幅 |
| 第 6 节 | `_electricalAngle`、`_normalizeAngle`、`setPhaseVoltage`、`setTorque` | 电角度、逆 Park、逆 Clarke、共同偏置 |
| 第 7 节 | 库版 `.ino` 和 `DengFOC.h` | 应用调用、接口声明、实现之间的关系 |

## 2. Arduino 的程序入口，用 C 的方式理解

Arduino 隐藏了底层入口。执行结构可以近似理解成：

```c
/* 结构示意，不是 ESP32 Arduino 内部入口的完整实现。 */
int main(void)
{
    platform_init();  /* 框架提前完成的系统初始化 */
    setup();          /* 执行一次 */

    while (1)
    {
        loop();       /* 不断重复 */
    }
}
```

`setup()` 对应 C 工程中的应用初始化，`loop()` 对应主循环中反复执行的控制任务。

## 3. 实际运行流程图

```mermaid
flowchart TD
    A["上电"] --> B["串口初始化：115200"]
    B --> C["三路 PWM 初始化<br/>30 kHz，8 位分辨率<br/>GPIO 32 / 33 / 25"]
    C --> D["I²C 初始化<br/>SDA 19，SCL 18，400 kHz"]
    D --> E["施加固定方向电压，等待 3 秒<br/>让转子对齐，记录电角度偏移"]
    E --> F["进入 loop"]
    F --> G["读取 AS5600<br/>得到连续机械角"]
    G --> H["位置误差 = 目标角 - DIR × 机械角"]
    H --> I["比例控制<br/>Uq = Kp × 误差 × 180 / π<br/>随后限幅"]
    I --> J["再次读取单圈机械角<br/>计算电角度"]
    J --> K["逆 Park 变换<br/>得到 Uα、Uβ"]
    K --> L["逆 Clarke 变换并加母线电压的一半<br/>得到 Ua、Ub、Uc"]
    L --> M["电压除以母线电压<br/>换算占空比，更新三路 PWM"]
    M --> N["处理串口接收<br/>收到完整一行就更新目标角"]
    N --> F
```

串口处理在本轮控制计算之后，所以新目标在下一轮生效。PWM 由硬件持续输出，CPU 只需更新占空比。

单文件版还在每轮开始打印一次 `getAngle()`，随后又读取一次作为位置反馈；流程图省略了这次调试打印。

## 4. Arduino 函数与 C SDK 逻辑对照

| 源码调用 | C SDK 视角下的操作 |
| --- | --- |
| `Serial.begin(115200)` | 配置 UART 波特率、收发引脚和驱动缓冲区，启用串口 |
| `Serial.available()` | 查询 UART 接收缓冲区还有多少字节未取出 |
| `Serial.read()` | 从接收缓冲区取出一个字节 |
| `Serial.print()` / `println()` | 数字转成字符串，再交给 UART 发送；`println()` 追加换行 |
| `pinMode(pin, OUTPUT)` | 配置 GPIO 输出模式；后面还要将 PWM 外设连接到引脚 |
| `ledcSetup(ch, 30000, 8)` | 配置 ESP32 LEDC PWM 通道所用定时器：30 kHz、8 位分辨率 |
| `ledcAttachPin(pin, ch)` | 配置引脚路由，把 PWM 通道输出接到指定 GPIO |
| `ledcWrite(ch, duty)` | 更新 PWM 占空比，类似定时器 PWM 中修改比较值 |
| `Wire.begin(19, 18, 400000UL)` | 初始化 I²C 主机，配置 SDA、SCL 及 400 kHz 总线时钟 |
| `delay(3000)` | 当前执行流程等待约 3000 ms；底层可能通过系统任务延时实现 |
| `String` 及相关操作 | 封装字符串缓存、拼接、查找、数字解析；C 中通常使用字符数组和解析函数 |

下面的 C 接口均为逻辑示意，不能直接当成某一种 SDK 的可编译移植代码。

### 4.1 PWM：把电压要求换算成硬件占空比

源码中的核心操作：

```cpp
float dc_a = _constrain(Ua / voltage_power_supply, 0.0f, 1.0f);
ledcWrite(0, dc_a * 255);
```

逻辑是：

```text
A 桥臂期望平均电压 Ua
    ↓ 除以母线电压，并限制在 0～1
PWM 占空比 dc_a
    ↓ 按代码使用的 8 位数值范围缩放
写入 PWM 外设
```

例如母线为 `12.6 V`，`Ua = 6.3 V`，期望占空比就是约 `50%`。整数计数会带来量化误差。

换成普通定时器 SDK 的思路：

```c
/* 具体计数边界和满占空比处理取决于外设。 */
compare = duty * period_counts;
timer_pwm_set_compare(channel, compare);
```

`ledcWrite()` 不计算 FOC，只把算法结果交给 PWM 硬件。

### 4.2 I²C：读取 AS5600 的角度寄存器

源码先读低字节：

```cpp
Wire.beginTransmission(0x36);
Wire.write(0x0D);
Wire.endTransmission();
Wire.requestFrom(0x36, 1);
while (Wire.available() == 0);
int low = Wire.read();
```

按步骤解释：

1. `beginTransmission()`：准备访问 7 位地址为 `0x36` 的从机。
2. `write()`：将寄存器地址 `0x0D` 放进发送缓冲区。
3. `endTransmission()`：提交写事务，把寄存器地址发给 AS5600。
4. `requestFrom()`：发起读事务，读取 1 字节到接收缓冲区。
5. `available()` / `read()`：检查接收数据，再从缓冲区取出字节。

这里发送 `0x0D` 是选择要读取的寄存器，不是把角度改成 `0x0D`。

用 C SDK 逻辑表达：

```c
uint8_t reg = 0x0D;
uint8_t low;

/* 伪接口，省略总线句柄、返回值和超时。 */
i2c_master_write(0x36, &reg, 1);
i2c_master_read(0x36, &low, 1);
```

源码随后用同样的方法读 `0x0C` 的高字节，再拼起来：

```c
uint16_t raw = ((uint16_t)high << 8) | low;
```

AS5600 一圈有 4096 个刻度，转换成弧度：

```c
float angle_rad = raw * (2.0f * PI / 4096.0f);
```

原代码的 `raw * 0.08789 * PI / 180` 是这个关系的近似写法。

### 4.3 连续角度：在单圈读数上加圈数

`getAngle_Without_track()` 返回单圈机械角，`getAngle()` 还通过相邻角度的跳变累计圈数。

```text
单圈读数：358° → 359° →   0° →   1°
连续角度：358° → 359° → 360° → 361°
```

源码判断相邻读数之差的绝对值是否超过一圈的 80%，据此增减 `full_rotations`，再计算：

```c
continuous_angle = full_rotations * (2.0f * PI) + single_turn_angle;
```

这是软件根据连续采样跟踪的圈数，要求采样足够及时；不是传感器直接提供的多圈绝对位置。

原实现把 `angle_prev` 初始化为 0，首次采样若接近一圈末端，可能被误判为一次跨圈。源码注释已标明这一限制，算法保持原样。

### 4.4 串口字符串：缓存一行，再解析目标角

程序的串口协议是：

```text
收到字符 → 存入缓冲区 → 遇到 '\n' → 转成浮点数 → 更新 motor_target
```

| Arduino 写法 | C 中对应的处理 |
| --- | --- |
| `static String received_chars` | 静态字符数组和当前长度 |
| `received_chars += inChar` | 字符写入数组，同时检查容量 |
| `indexOf('\n')` | 查找换行符，例如使用 `strchr()` |
| `substring(...).toDouble()` | 取出数字字符串，用 `strtof()` 或 `strtod()` 解析 |
| `received_chars = ""` | 长度清零，准备接收下一条命令 |

原源码注释写着“检测逗号”，实际检查的是换行符 `\n`；配套注释现已更正。

## 5. 位置闭环中的关键变量

主循环中的控制表达式拆开后是：

```c
float actual_angle = DIR * Sensor_Angle;
float error_rad = motor_target - actual_angle;
float error_deg = error_rad * 180.0f / PI;
float Uq = Kp * error_deg;
```

| 变量 | 含义 |
| --- | --- |
| `motor_target` | 目标机械角，单位为弧度；输入 `1.5708` 约对应 `90°` |
| `Sensor_Angle` | 编码器提供的连续机械角，单位为弧度 |
| `DIR` / `Sensor_DIR` | 修正传感器角度增加方向与控制方向的关系 |
| `Kp` | 位置比例增益；本代码乘的是角度制误差，可按 V/° 理解 |
| `Uq` | q 轴电压指令，单位为伏特 |
| `PP` / `Motor_PP` | 极对数；示例配置为 7 |
| `zero_electric_angle` | 转子对齐后记录的电角度偏移 |
| `angle_el` | 用于电压变换的电角度，单位为弧度 |

单文件版在调用 `setPhaseVoltage()` 前将 `Uq` 限制到 `[-6, 6] V`；库版在 `setTorque()` 内限制到母线电压的一半，即示例配置下的 `[-6.3, 6.3] V`。

## 6. 电角度与三相输出的关系

电角度的来源：

```c
angle_el = normalize(DIR * PP * single_turn_angle
                     - zero_electric_angle);
```

`PP = 7` 表示转子机械转一圈，电角度变化七圈。`normalize()` 将角度归一化到 `[0, 2π)`。

位置反馈需要连续机械角，以便区分转过了多少圈；电压变换使用归一化后的电角度。

这一版按 `Ud = 0` 计算逆 Park 变换：

```c
Ualpha = -Uq * sin(angle_el);
Ubeta  =  Uq * cos(angle_el);
```

然后做逆 Clarke 变换，并加上共同的母线电压一半作为偏置：

```c
Ua = Ualpha + voltage_power_supply / 2;
Ub = (sqrt(3) * Ubeta - Ualpha) / 2 + voltage_power_supply / 2;
Uc = (-Ualpha - sqrt(3) * Ubeta) / 2 + voltage_power_supply / 2;
```

三路共同增加的偏置不改变相间电压差，便于把输出换算成非负的 PWM 占空比。

```text
位置误差 → Uq 的大小和正负
机械角   → 电角度 → 电压矢量的方向
                     ↓
                 Uα、Uβ
                     ↓
                Ua、Ub、Uc
                     ↓
              三路 PWM 占空比
```

## 7. 从单文件版对应到库版

| 单文件版中的逻辑 | 库版中的位置 |
| --- | --- |
| `setup()` 中设置母线电压、配置 PWM、初始化传感器 | `DFOC_Vbus()` |
| `setup()` 中施加对齐电压、等待、记录偏移 | `DFOC_alignSensor()` |
| `getAngle()` | 由 `DFOC_M0_Angle()` 包装调用 |
| `setPhaseVoltage()` 的电压变换和输出 | `setTorque()`，并在内部限制 `Uq` |
| 直接读取 `motor_target` | `serial_motor_target()` |
| 位置比例控制表达式 | 仍然保留在应用层 `loop()` 中 |

库版主要改变了代码组织方式，理解单文件版后再看库版，会更容易区分应用逻辑、算法和外设驱动。

## 8. 阅读时容易被误导的地方

- `sin/cos/sqrt/fmod` 是数学库运算，C 中也能使用。处理 `float` 时常用 `sinf/cosf/sqrtf/fmodf`；浮点绝对值用 `fabsf`，不要直接照搬成 C 的整数 `abs()`。
- 原 `_normalizeAngle()` 注释已更正：`fmod()` 的非零余数符号跟随被除数，不是除数。源码对负余数加上 `2π` 的处理是合理的。
- 原 `readTwoBytes()` 注释声称出错返回 `-1`，现已更正。实际没有对应的错误返回路径，接收不到数据时可能一直等在 `while` 中；无符号 `word` 接收初值 `-1` 后是 `0xFFFF`。
- `setTorque()` 的参数是电压，名字不能当成实际转矩的单位说明。
- 对齐时记录的是电角度偏移，不等于把用于位置反馈的连续机械角清零。
- `DengFOC.h` 将 `setTorque()` 声明为返回 `float`，而 `DengFOC.cpp` 中实现为 `void`。这是原源码已有的接口不一致，本次仅添加说明，未修改声明或实现。
- 单文件版 `setPhaseVoltage()` 虽然有 `Ud` 参数，但当前公式没有使用它；传入非零 `Ud` 不会得到完整的 dq 电压变换。
- 30 kHz 是硬件 PWM 频率，不是位置控制循环频率；此代码没有配置固定控制周期。

第一遍阅读先抓住四个量：**目标机械角、反馈机械角、Uq、电角度**，再沿着“角度读取 → 控制计算 → 电压变换 → PWM 输出”追函数。

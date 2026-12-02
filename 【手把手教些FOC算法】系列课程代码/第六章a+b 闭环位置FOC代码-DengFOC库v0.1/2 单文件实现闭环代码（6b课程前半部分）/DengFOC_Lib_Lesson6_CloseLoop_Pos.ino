//灯哥开源，遵循GNU协议，转载请著名版权！
//GNU开源协议（GNU General Public License, GPL）是一种自由软件许可协议，保障用户能够自由地使用、研究、分享和修改软件。
//该协议的主要特点是，要求任何修改或衍生的作品必须以相同的方式公开发布，即必须开源。此外，该协议也要求在使用或分发软件时，必须保留版权信息和许可协议。GNU开源协议是自由软件基金会（FSF）制定和维护的一种协议，常用于GNU计划的软件和其他自由软件中。
//仅在DengFOC官方硬件上测试过，欢迎硬件购买/支持作者，淘宝搜索店铺：灯哥开源
//你的支持将是接下来做视频和持续开源的经费，灯哥在这里先谢谢大家了
//PWM输出引脚定义

/*
 * 配套阅读：上一级目录《第六章代码阅读与C语言SDK逻辑汇总.md》。
 * 注释中的【文档 x】对应汇总文档的章节号，可按函数名双向查找。
 * 本文件包含控制算法和外设输出；先读初始化与主循环，再沿文档第 1 节追函数。
 */

#include "AS5600.h"

// 【文档 4.1】三相 PWM 输出引脚；这些引脚输出逻辑信号，由外部驱动器驱动功率级。
int pwmA = 32;
int pwmB = 33;
int pwmC = 25;

//初始变量及函数定义
#define _constrain(amt,low,high) ((amt)<(low)?(low):((amt)>(high)?(high):(amt)))
//宏定义实现的一个约束函数,用于限制一个值的范围。
//具体来说，该宏定义的名称为 _constrain，接受三个参数 amt、low 和 high，分别表示要限制的值、最小值和最大值。该宏定义的实现使用了三元运算符，根据 amt 是否小于 low 或大于 high，返回其中的最大或最小值，或者返回原值。
//换句话说，如果 amt 小于 low，则返回 low；如果 amt 大于 high，则返回 high；否则返回 amt。这样，_constrain(amt, low, high) 就会将 amt 约束在 [low, high] 的范围内。
// 【文档 4.1】各桥臂目标电压上限（V）；和母线电压是不同用途的变量。
float voltage_limit=12.6;
// 母线电压设定值（V），用于把桥臂电压换成占空比；这里没有 ADC 测量。
float voltage_power_supply=12.6;
// 课程遗留变量，在本章闭环计算中未使用。
float shaft_angle=0,open_loop_timestamp=0;
// 电角度偏移用 rad；Ualpha/Ubeta/Ua/Ub/Uc 用 V；dc_a/b/c 是 0～1 占空比。
float zero_electric_angle=0,Ualpha,Ubeta=0,Ua=0,Ub=0,Uc=0,dc_a=0,dc_b=0,dc_c=0;
// 3π/2 rad，即 270°；启动对齐使用的固定变换角度。
#define _3PI_2 4.71238898038f

// 【文档 5、6】示例电机为 7 极对，传感器方向取 -1；这两个值须与硬件对应。
int PP=7,DIR=-1;
// 【文档 6】机械角 → 电角度：方向修正 × 极对数 × 单圈机械角 - 对齐偏移。
// PP=7 表示机械转一圈，电角度变化七圈。结果归一化后供 sin/cos 使用，单位 rad。
// 此调用会再次读 I²C，并非复用 loop 中的 Sensor_Angle；两次采样时刻略有不同。
float _electricalAngle(){
  return  _normalizeAngle((float)(DIR *  PP) * getAngle_Without_track()-zero_electric_angle);
}


// 【文档 6】归一化到 [0, 2π)，避免角度无限增长；输入输出均为 rad。
// C SDK 不负责此计算：fmod 属于 <math.h>，处理 float 时可使用 fmodf。
float _normalizeAngle(float angle){
  float a = fmod(angle, 2*PI);   //取余运算可以用于归一化，列出特殊值例子算便知
  return a >= 0 ? a : (a + 2*PI);  
  //三目运算符。格式：condition ? expr1 : expr2 
  //其中，condition 是要求值的条件表达式，如果条件成立，则返回 expr1 的值，否则返回 expr2 的值。可以将三目运算符视为 if-else 语句的简化形式。
  //fmod 的非零余数符号跟随被除数 angle；例如 -PI/2 取余后仍为负数。
  //例如，当 angle 的值为 -PI/2，_2PI 的值为 2PI 时，fmod(angle, _2PI) 将返回一个负数。在这种情况下，可以通过将负数的余数加上 _2PI 来将角度归一化到 [0, 2PI) 的范围内，以确保角度的值始终为正数。
}


// 【文档 4.1、6】将三路桥臂平均电压目标（V）换成占空比并更新 PWM 外设。
// Ua/Ub/Uc 已含共同偏置；除以母线电压后得到 0～1 的比例。
// 母线电压必须已正确配置；这里是用设定值计算，并没有 ADC 实测母线电压。
void setPwm(float Ua, float Ub, float Uc) {

  // 限制上限
  Ua = _constrain(Ua, 0.0f, voltage_limit);
  Ub = _constrain(Ub, 0.0f, voltage_limit);
  Uc = _constrain(Uc, 0.0f, voltage_limit);
  // 计算占空比
  // 限制占空比从0到1
  dc_a = _constrain(Ua / voltage_power_supply, 0.0f , 1.0f );
  dc_b = _constrain(Ub / voltage_power_supply, 0.0f , 1.0f );
  dc_c = _constrain(Uc / voltage_power_supply, 0.0f , 1.0f );

  //写入PWM到PWM 0 1 2 通道
  // LEDC 通道 0/1/2 对应 A/B/C；乘 255 后传给 8 位占空比接口，有整数化误差。
  // C SDK 类比：更新定时器比较值（CCR）；具体计数边界依赖所用外设。
  // CPU 只更新数值，硬件按 30 kHz 持续输出；30 kHz 不代表 loop 也以 30 kHz 运行。
  ledcWrite(0, dc_a*255);
  ledcWrite(1, dc_b*255);
  ledcWrite(2, dc_c*255);
}

// 【文档 6】Uq 单位 V，angle_el 单位 rad；把电压指令变成三路 PWM。
// 虽然接口有 Ud 参数，当前实现没有使用它，实际只支持这里的 Ud=0 公式。
// 位置控制时 Uq 的 ±6 V 限幅在 loop 中执行；此函数本身没有同样的 Uq 限幅。
void setPhaseVoltage(float Uq,float Ud, float angle_el) {
  angle_el = _normalizeAngle(angle_el);
  // 【文档 6】逆 Park：把转子 dq 坐标中的电压转成静止 αβ 坐标中的电压。
  // 本章按 Ud=0 化简为下面两式，Uq 控制电压大小和正负，angle_el 决定方向。
  // sin/cos 是数学函数；C 中对应 sinf/cosf，不是 Arduino 的外设封装。
  Ualpha =  -Uq*sin(angle_el); 
  Ubeta =   Uq*cos(angle_el); 

  // 【文档 6】逆 Clarke：αβ → 三相；各相再共同增加 Vbus/2。
  // 共同偏置不会改变相间电压差，却能让桥臂目标落在可用的非负电压范围。
  // 之后由 setPwm 换算占空比，最终通过功率驱动器作用于电机。
  Ua = Ualpha + voltage_power_supply/2;
  Ub = (sqrt(3)*Ubeta-Ualpha)/2 + voltage_power_supply/2;
  Uc = (-Ualpha-sqrt(3)*Ubeta)/2 + voltage_power_supply/2;
  setPwm(Ua,Ub,Uc);
}

// 【文档 2、3】启动后执行一次：UART → PWM → I²C → 转子对齐。
void setup() {
  // C SDK 类比：在 main 的 while(1) 前配置 UART 波特率和收发驱动。
  Serial.begin(115200);
  //PWM设置
  // 【文档 4】先配置 GPIO 输出；PWM 信号与引脚的连接由后面的 AttachPin 完成。
  pinMode(pwmA, OUTPUT);
  pinMode(pwmB, OUTPUT);
  pinMode(pwmC, OUTPUT);
  // 【文档 4.1】配置 LEDC PWM：通道号、频率 Hz、分辨率 bit。
  // C SDK 类比：选择定时器时钟、配置周期和 PWM 通道；本代码使用 ESP32 Arduino 的接口。
  ledcSetup(0, 30000, 8);  //pwm频道, 频率, 精度
  ledcSetup(1, 30000, 8);  //pwm频道, 频率, 精度
  ledcSetup(2, 30000, 8);  //pwm频道, 频率, 精度
  // 配置 GPIO 路由：通道0→GPIO32，通道1→GPIO33，通道2→GPIO25。
  ledcAttachPin(pwmA, 0);
  ledcAttachPin(pwmB, 1);
  ledcAttachPin(pwmC, 2);
  // 将文本交给 UART 发送并追加换行；不是电机控制运算。
  Serial.println("完成PWM初始化设置");
  // 初始化 I²C 和 AS5600 读取所需的总线；实现见 AS5600.cpp。
  BeginSensor();
  // 【文档 3、6】对齐：施加 Uq=3 V、angle_el=3π/2 的固定电压矢量。
  // 代入逆 Park 可得 Ualpha≈3 V、Ubeta≈0，让转子趋向固定方向以建立电角度基准。
  setPhaseVoltage(3, 0,_3PI_2);
  // 等待约 3 秒让转子稳定；这段时间不执行位置闭环，PWM 硬件仍在输出。
  delay(3000);
  // 首次启动时 zero_electric_angle 为 0，故读到的是 DIR*PP*机械角的归一化值。
  // 保存它后，后续电角度会减去此偏移；这不等于将连续机械角或目标位置清零。
  // 本流程按启动时执行一次设计；重复调用时不能忽略已有偏移的影响。
  zero_electric_angle=_electricalAngle();
  // 对齐完成后把 Uq 置 0，三路目标均为 Vbus/2，相间目标电压差为 0。
  // 这并不是关闭 PWM 外设或把所有引脚拉低。
  setPhaseVoltage(0, 0,_3PI_2);
  Serial.print("0电角度：");Serial.println(zero_electric_angle);
  

}


//==============串口接收==============
// 【文档 4.4、5】全局目标位置，单位 rad；静态存储期变量未显式赋值时初值为 0。
float motor_target;
// 沿用课程变量名，但实际保存的是换行符位置，并非逗号位置。
int commaPosition;
// 【文档 4.4】协议：ASCII 数字 + 换行。例如发送 1.5708 后换行，表示约 90°。
// C SDK 思路：UART 接收缓冲区 → char 数组累计一行 → strtof 解析 → 更新目标。
// 函数只处理已到达的数据；尚未收到换行的半条命令留在 static 缓冲区中。
// 原实现未限制字符串长度，也未严格校验数字格式；这里仅解释原有逻辑。
String serialReceiveUserCommand() {
  
  // static 使缓冲区跨函数调用保留，下一轮可接着收尚未结束的一行。
  static String received_chars;
  
  // 本次调用处理的最后一条完整命令；没有完整行时仍为空字符串。
  String command = "";

  // 查询驱动 RX 缓冲区，逐字节取出；available() 返回未读取的字节数。
  while (Serial.available()) {
    // read() 从接收缓冲区取出一个字节，类比 C 驱动的 UART_ReadByte。
    char inChar = (char)Serial.read();
    // 追加字符。C 中一般使用 char 数组和长度下标，并自行检查边界。
    received_chars += inChar;

    // 遇到 LF 换行才解析；只发送数字而不发送换行，不会更新目标。
    if (inChar == '\n') {
      
      // execute the user command
      command = received_chars;

      commaPosition = command.indexOf('\n');//查找换行符的位置
      if(commaPosition != -1)//找到换行符后解析前面的数字
      {
          // substring 取换行前的字符，toDouble 转为数值，再赋给 float。
          // 这里的单位是 rad；乘 180/PI 的位置在闭环计算中，不在串口解析中。
          motor_target = command.substring(0,commaPosition).toDouble();            //电机角度
          // 将已解析的目标回显到串口，便于核对命令是否收到。
          Serial.println(motor_target);
      }
      // 清空已处理的这一行；下一条命令从空缓冲区开始。
      received_chars = "";
    }
  }
  return command;
}
// 【文档 2、3、5】不断重复的一次位置控制计算；不是定时器中断回调。
// 本代码没有固定控制周期，串口打印和 I²C 读取耗时都会影响循环频率。
void loop() {
  // 调试输出：getAngle() 会读 I²C 并更新多圈跟踪，不只是打印缓存值。
  Serial.println(getAngle());
  // 再读一次连续机械角（rad）用于控制，所以这一轮存在多次传感器读取。
  float Sensor_Angle=getAngle();
  // 位置比例增益，可按 V/° 理解；位置误差在下方由 rad 换算成度。
  float Kp=0.133;
  // 【文档 5】按从内到外读：
  // 1. motor_target - DIR*Sensor_Angle：目标与方向修正后的反馈之差（rad）。
  // 2. 乘 180/PI 换成度，再乘 Kp 得到 Uq（V），并限制到 [-6, 6] V。
  // 3. Ud 传 0；_electricalAngle() 再次读取单圈角并计算电角度（rad）。
  // 4. setPhaseVoltage 做两次逆变换，再由 setPwm 更新硬件 PWM。
  // 目标位置决定误差；电角度决定电压矢量方向，二者不能混淆。
  setPhaseVoltage(_constrain(Kp*(motor_target-DIR*Sensor_Angle)*180/PI,-6,6),0,_electricalAngle());
  // 接收并解析已到达的串口数据；若更新目标，下一轮闭环计算才会用到。
  serialReceiveUserCommand();
}
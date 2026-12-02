//灯哥开源，遵循GNU协议，转载请著名版权！
//GNU开源协议（GNU General Public License, GPL）是一种自由软件许可协议，保障用户能够自由地使用、研究、分享和修改软件。
//该协议的主要特点是，要求任何修改或衍生的作品必须以相同的方式公开发布，即必须开源。此外，该协议也要求在使用或分发软件时，必须保留版权信息和许可协议。GNU开源协议是自由软件基金会（FSF）制定和维护的一种协议，常用于GNU计划的软件和其他自由软件中。
//仅在DengFOC官方硬件上测试过，欢迎硬件购买/支持作者，淘宝搜索店铺：灯哥开源
//你的支持将是接下来做视频和持续开源的经费，灯哥在这里先谢谢大家了

/*
 * 配套阅读：上一级目录《第六章代码阅读与C语言SDK逻辑汇总.md》。
 * 注释中的【文档 x】对应汇总文档的章节号，可按函数名双向查找。
 * 库版应用入口：先看 setup/loop，再按文档第 7 节进入 DengFOC.cpp。
 */

#include "DengFOC.h"

// 【文档 5、6】方向和极对数须与实际硬件对应；对齐函数接收同一组配置。
int Sensor_DIR=-1;    //传感器方向
int Motor_PP=7;    //电机极对数

// 【文档 2、3】上电后执行一次，类比 C main() 中进入 while(1) 之前的初始化。
void setup() {
  // C SDK 类比：初始化 UART，波特率 115200，建立收发缓冲区。
  Serial.begin(115200);
  // 除了保存 12.6 V，还配置三路 PWM 和 I²C；并没有控制电源真的输出 12.6 V。
  DFOC_Vbus(12.6);   //设定驱动器供电电压
  // 固定矢量对齐，等待转子稳定并记录电角度偏移；详见库实现。
  DFOC_alignSensor(Motor_PP,Sensor_DIR);
}

// 【文档 2、3、5】不断重复，类比 C 主循环中的一次控制计算。
// 顺序：读取机械角 → 位置比例控制 → 根据电角度输出 PWM → 接收新目标。
// 代码没有配置固定控制周期；I²C 和串口处理耗时会影响循环频率。
void loop() 
{
  //输出角度值
  //Serial.print("当前角度：");
  //Serial.println(DFOC_M0_Angle());
  //输出角度值
  // 比例增益按 V/° 理解：下方先把 rad 误差乘 180/PI 换为度。
  float Kp=0.133;
  // 连续机械角（rad），这里尚未修正方向。
  float Sensor_Angle=DFOC_M0_Angle();
  // 【文档 5、6】误差(rad)=目标-Sensor_DIR*反馈；Uq(V)=Kp*误差*180/PI。
  // _electricalAngle() 再次读编码器并换算电角度；它不是目标位置。
  // setTorque 内限幅到 ±Vbus/2，然后做逆 Park、逆 Clarke 和 PWM 更新。
  // 这是位置 P 控制加电压输出，没有速度环、电流采样或电流闭环。
  setTorque(Kp*(serial_motor_target()-Sensor_DIR*Sensor_Angle)*180/PI,_electricalAngle());   //位置闭环
  // 下方保留的是另一种调试用法：取消其注释会把串口数值直接当 Uq（V），绕过位置控制。
  //setTorque(serial_motor_target(),_electricalAngle());   //电压力矩
  // 完整串口命令在本轮最后处理，新目标从下一轮计算开始生效。
  serialReceiveUserCommand(); 
}

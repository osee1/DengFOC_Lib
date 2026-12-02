//灯哥开源，遵循GNU协议，转载请著名版权！
//GNU开源协议（GNU General Public License, GPL）是一种自由软件许可协议，保障用户能够自由地使用、研究、分享和修改软件。
//该协议的主要特点是，要求任何修改或衍生的作品必须以相同的方式公开发布，即必须开源。此外，该协议也要求在使用或分发软件时，必须保留版权信息和许可协议。GNU开源协议是自由软件基金会（FSF）制定和维护的一种协议，常用于GNU计划的软件和其他自由软件中。
//仅在DengFOC官方硬件上测试过，欢迎硬件购买/支持作者，淘宝搜索店铺：灯哥开源
//你的支持将是接下来做视频和持续开源的经费，灯哥在这里先谢谢大家了
//函数声明

/*
 * 配套阅读：上一级目录《第六章代码阅读与C语言SDK逻辑汇总.md》。
 * 注释中的【文档 x】对应汇总文档的章节号，可按函数名双向查找。
 * 库对外接口，按文档第 7 节映射到单文件版；实现见 DengFOC.cpp。
 */

// 【文档 4.1】三路桥臂电压（V）→ PWM 占空比。
void setPwm(float Ua, float Ub, float Uc);
// 【文档 6】Uq 单位 V，angle_el 单位 rad；按 Ud=0 计算三相输出。
// 原源码此处声明为 float，而 .cpp 实现为 void，存在返回类型不一致；本次仅注释，不改接口。
float setTorque(float Uq,float angle_el);
// 【文档 6】将输入弧度归一化到 [0, 2π)。
float _normalizeAngle(float angle);
// 【文档 3、7】记录母线电压（V），初始化三路 PWM，并初始化传感器 I²C。
void DFOC_Vbus(float power_supply);
// 【文档 3、6】传入极对数和方向，施加固定电压进行启动对齐，记录电角度偏移。
void DFOC_alignSensor(int _PP,int _DIR);
// 【文档 6】读取单圈机械角并换算电角度（rad），内部会访问 I²C。
float _electricalAngle();
// 【文档 4.3、5】读取连续机械角（rad），尚未乘方向修正值。
float DFOC_M0_Angle();
// 【文档 4.4】取最近一次完整串口命令更新的目标角（rad），不主动读串口。
float serial_motor_target();
// 【文档 4.4】读取 UART 缓冲区，收齐一行后更新目标；返回本次最后一条完整命令。
// String 是 Arduino C++ 类型；纯 C 移植时需改成字符数组等表示。
String serialReceiveUserCommand();

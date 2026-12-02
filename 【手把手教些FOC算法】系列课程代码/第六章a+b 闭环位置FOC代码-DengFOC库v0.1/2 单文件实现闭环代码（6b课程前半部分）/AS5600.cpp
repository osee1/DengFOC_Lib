//灯哥开源，遵循GNU协议，转载请著名版权！
//GNU开源协议（GNU General Public License, GPL）是一种自由软件许可协议，保障用户能够自由地使用、研究、分享和修改软件。
//该协议的主要特点是，要求任何修改或衍生的作品必须以相同的方式公开发布，即必须开源。此外，该协议也要求在使用或分发软件时，必须保留版权信息和许可协议。GNU开源协议是自由软件基金会（FSF）制定和维护的一种协议，常用于GNU计划的软件和其他自由软件中。
//仅在DengFOC官方硬件上测试过，欢迎硬件购买/支持作者，淘宝搜索店铺：灯哥开源
//你的支持将是接下来做视频和持续开源的经费，灯哥在这里先谢谢大家了


/*
 * 配套阅读：上一级目录《第六章代码阅读与C语言SDK逻辑汇总.md》。
 * 注释中的【文档 x】对应汇总文档的章节号，可按函数名双向查找。
 * 本文件是角度传感器驱动：I²C 寄存器读取 → 单圈弧度 → 软件多圈角度。
 */

#include "Wire.h" 
#include "AS5600.h"
#include <Arduino.h> 

// 【文档 4.2】AS5600 的 RAW ANGLE 高/低字节地址；有效角度为 12 位（0～4095）。
int _raw_ang_hi = 0x0c;
int _raw_ang_lo = 0x0d;
// 0x36 是 7 位 I²C 从机地址。移植时要按具体 SDK 确认地址参数是否需要左移。
int _ams5600_Address = 0x36;
// 原课程保留变量，本文件未使用。
int ledtime = 0;
// 【文档 4.3】软件记录的跨圈次数；掉电不保存。angle_prev 保存上一次单圈角。
int32_t full_rotations=0; // full rotation tracking;
float angle_prev=0; 

// 【文档 3、4.2】传感器总线初始化；C SDK 中对应 I²C 外设和引脚初始化。
// Wire 是 Arduino 的 I²C 驱动对象；其成员函数可理解为操作同一个总线句柄。
void BeginSensor() {
  // SDA=GPIO19，SCL=GPIO18，时钟=400 kHz；UL 表示无符号长整型常量。
  Wire.begin(19,18, 400000UL);
  // 当前流程等待约 1000 ms，留出启动稳定时间；这里没有读角度或校准。
  delay(1000);
}
// 【文档 4.2】分别读低、高寄存器，再拼成一个数。
// 每个字节都使用“写寄存器地址 → 读 1 字节”的事务；本代码没有连续读两个字节。
// word 是 Arduino 的无符号 16 位类型，可按 uint16_t 理解。
// 注意：函数没有实现错误返回分支；接收不到数据时，下面的 while 可能一直等待。
word readTwoBytes(int in_adr_hi, int in_adr_lo)
{
  // 无符号 word 接收 -1 后为 0xFFFF；这只是初值，不代表实现了错误处理。
  word retVal = -1;
 
  /* 读低位：先设置芯片内部的寄存器地址指针，再发起读事务。 */
  // 准备从机地址和发送缓冲区；真正提交写事务在 endTransmission()。
  Wire.beginTransmission(_ams5600_Address);
  // 加入低字节寄存器地址 0x0D；不是向角度寄存器写入一个角度值。
  Wire.write(in_adr_lo);
  // 提交发送：从机地址 + 写方向 + 寄存器地址；默认以 STOP 结束。
  Wire.endTransmission();
  // 发起读事务，把 1 字节数据放入驱动接收缓冲区。
  Wire.requestFrom(_ams5600_Address, 1);
  // available() 查缓冲区，不是发起新的读操作；空循环没有自行设置超时。
  while(Wire.available() == 0);
  // 从接收缓冲区取出低字节；高字节的 read() 同理。
  int low = Wire.read();
 
  /* 读高位 */  
  // 准备从机地址和发送缓冲区；真正提交写事务在 endTransmission()。
  Wire.beginTransmission(_ams5600_Address);
  // 同样选择高字节寄存器 0x0C。
  Wire.write(in_adr_hi);
  // 提交发送：从机地址 + 写方向 + 寄存器地址；默认以 STOP 结束。
  Wire.endTransmission();
  // 发起读事务，把 1 字节数据放入驱动接收缓冲区。
  Wire.requestFrom(_ams5600_Address, 1);
  // available() 查缓冲区，不是发起新的读操作；空循环没有自行设置超时。
  while(Wire.available() == 0);
  int high = Wire.read();
  
  // 高字节移到 bit15..8，再与低字节合并。AS5600 的角度有效位是 bit11..0。
  // 分两次事务读取时，转子运动可能使高低字节来自不同采样时刻。
  retVal = (high << 8) | low;
  
  return retVal;
}

// 【文档 4.2】返回编码器原始计数，还没有角度单位；调用会实际访问 I²C 总线。
word getRawAngle()
{
  return readTwoBytes(_raw_ang_hi, _raw_ang_lo);
}

// 【文档 4.2、6】单圈机械角，单位 rad，约处于 [0, 2π)。
// 0.08789 ≈ 360/4096（度/刻度），再乘 PI/180 得到弧度。
// 精确换算关系：raw * (2π / 4096)；这里保留课程中的近似系数。
float getAngle_Without_track()
{
  return getRawAngle()*0.08789* PI / 180;    //得到弧度制的角度
}

// 【文档 4.3、5】连续机械角，用于位置反馈；不会在每转一圈时简单归零。
// 思路：连续角 = 软件圈数 × 2π + 当前单圈角；本函数每次调用都会读取传感器。
// 不是硬件多圈编码器：要求相邻采样足够及时，软件也无法知道上电前转过多少圈。
// 原实现 angle_prev 从 0 开始，首次读数接近一圈末端时可能被误判成跨圈。
// 因此这里也不能把启动后的圈数直接当成已校准的绝对位置。
float getAngle()
{
    float val = getAngle_Without_track();
    // 求相邻单圈角之差。跨越 0/2π 时，读数会出现接近一整圈的跳变。
    float d_angle = val - angle_prev;
    //计算旋转的总圈数
    //通过判断角度变化是否大于80%的一圈(0.8f*6.28318530718f)来判断是否发生了溢出，如果发生了，则将full_rotations增加1（如果d_angle小于0）或减少1（如果d_angle大于0）。
    // 359°→1°：差为负的大跳变，圈数 +1；1°→359°：差为正的大跳变，圈数 -1。
    // C 移植时用 fabsf(d_angle) 取浮点绝对值，不能照搬成整数版本 abs()。
    if(abs(d_angle) > (0.8f*6.28318530718f) ) full_rotations += ( d_angle > 0 ) ? -1 : 1; 
    // 更新历史读数，供下一次调用比较。
    angle_prev = val;
    return (float)full_rotations * 6.28318530718f + angle_prev;
    
}

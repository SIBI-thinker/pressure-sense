/*
 SMART AFO AI V2 - ESP32 starter
 HX711 DT=32 SCK=33 | EMG=34 | MPU6050 SDA=22 SCL=21
 GPS RX=17 TX=16 | OLED SDA=22 SCL=21 | Buzzer=25 | Vibration=27

 Sends simulated CSV now: time_s,force_n,emg,ax,ay,az
 Replace simulation with real sensor readings when hardware is available.
*/
void setup(){ Serial.begin(115200); delay(1000); }
void loop(){
  float t=millis()/1000.0;
  float forceN=180.0+40.0*(sin(t*2.0)+1.0)/2.0;
  float emg=0.35+0.20*(sin(t*2.0+0.5)+1.0)/2.0;
  float ax=0.15*sin(t*2.0), ay=0.10*cos(t*2.0), az=1.0+0.10*sin(t*2.0);
  Serial.printf("%.3f,%.2f,%.4f,%.4f,%.4f,%.4f\n",t,forceN,emg,ax,ay,az);
  delay(20);
}

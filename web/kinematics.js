// Same analytical pin-slot closure as app/workbench/kinematics.py.
// Server validation remains authoritative for every persisted definition.
const rotate = ([x,y,z], angle) => [x, Math.cos(angle)*y-Math.sin(angle)*z, Math.sin(angle)*y+Math.cos(angle)*z];
export function mechanismPose(project, progress = project.mechanism.progress) {
  const m = project.mechanism, a = m.drive_pivot_mm, b = m.follower_pivot_mm;
  const state = t => {
    const angle = m.closed_angle_deg*t, offset = rotate([0,0,-m.pin_radius_mm],angle*Math.PI/180);
    const pin = a.map((v,i)=>v+offset[i]);
    return {angle,pin,slider:Math.hypot(pin[1]-b[1],pin[2]-b[2]),follower:Math.atan2(b[2]-pin[2],b[1]-pin[1])*180/Math.PI};
  };
  const base = state(0), pose = state(progress);
  const parts = structuredClone(project.parts);
  for(const part of parts){
    const driver=m.driver_ids.includes(part.id), follower=m.follower_ids.includes(part.id);
    if(m.pin_ids.includes(part.id)) part.position_mm=part.position_mm.map((v,i)=>v+pose.pin[i]-base.pin[i]);
    else if(driver||follower){
      const pivot=driver?a:b, angle=driver?pose.angle:pose.follower-base.follower;
      const offset=rotate(part.position_mm.map((v,i)=>v-pivot[i]),angle*Math.PI/180);
      part.position_mm=pivot.map((v,i)=>v+offset[i]); part.rotation_deg[0]+=angle;
    }
  }
  return {parts,progress,angle:pose.angle,follower:pose.follower,slider:pose.slider,travel:pose.slider-base.slider};
}

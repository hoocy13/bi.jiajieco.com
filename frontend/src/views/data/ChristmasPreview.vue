<script setup>
import { ref } from 'vue'
defineProps({ src: String, alt: String })
const emit = defineEmits(['step'])
const scale = ref(1), x = ref(0), y = ref(0)
let origin
const clamp = (v, limit) => Math.min(limit, Math.max(-limit, v))
function point(touches) {
  const [a,b=a] = touches
  return {x:(a.clientX+b.clientX)/2, y:(a.clientY+b.clientY)/2,
    distance:Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY)}
}
function start(e) {
  origin = {...point(e.touches), scale:scale.value, left:x.value, top:y.value}
}
function move(e) {
  if(!origin) return
  const p = point(e.touches)
  const box = e.currentTarget.getBoundingClientRect()
  if(origin.distance) scale.value = Math.min(5,Math.max(1,origin.scale*p.distance/origin.distance))
  const ratio = scale.value/origin.scale
  const dx = origin.x-box.left-box.width/2
  const dy = origin.y-box.top-box.height/2
  x.value = clamp(p.x-origin.x + dx + (origin.left-dx)*ratio,box.width*(scale.value-1)/2)
  y.value = clamp(p.y-origin.y + dy + (origin.top-dy)*ratio,box.height*(scale.value-1)/2)
}
function end(e) {
  if(e.touches.length) return start(e)
  if(origin && !origin.distance && origin.scale===1 && scale.value===1) {
    const dx = e.changedTouches[0].clientX-origin.x
    if(Math.abs(dx)>50 && Math.abs(dx)>Math.abs(e.changedTouches[0].clientY-origin.y))
      emit('step', dx<0 ? 1 : -1)
  }
  origin=null
}
function reset() {
  scale.value=1
  x.value=y.value=0
  origin=null
}
</script>
<template>
  <div class="zoom" @touchstart="start" @touchmove.prevent="move" @touchend="end" @touchcancel="reset">
    <img class="large" :src="src" :alt="alt" draggable="false"
      :style="{transform:'translate('+x+'px,'+y+'px) scale('+scale+')'}">
    <button v-if="scale>1" @click="reset">还原</button>
  </div>
</template>
<style scoped>
.zoom{position:relative;overflow:hidden;touch-action:none;height:55vh;height:min(55dvh,calc(100dvh - 220px));min-height:110px;user-select:none}
.large{width:100%;height:100%;object-fit:contain;display:block}
button{position:absolute;bottom:6px;right:6px;border:0;border-radius:20px;padding:10px 16px;color:white;background:#0009}
</style>

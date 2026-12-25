<script setup>
import { computed, ref } from 'vue'

const props = defineProps({ src: String, thumbnail: String, original: String, alt: String })
const emit = defineEmits(['step'])
const viewport = ref(null)
const requestOriginal = ref(false)
const originalReady = ref(false)
const loaded = ref(false)
const aspect = ref(1)
const scale = ref(1), x = ref(0), y = ref(0)
const transform = computed(() => 'translate('+x.value+'px,'+y.value+'px) scale('+scale.value+')')
const dragging = ref(false)
let origin
function measure(e) {
  aspect.value = e.target.naturalWidth / e.target.naturalHeight
}
function position(left, top) {
  const { clientWidth:w, clientHeight:h } = viewport.value
  const clamp = (value, range) => Math.sign(value)*Math.min(Math.abs(value),Math.max(0,range/2))
  x.value = clamp(left, Math.min(w,h*aspect.value)*scale.value-w)
  y.value = clamp(top, Math.min(h,w/aspect.value)*scale.value-h)
}
function point(touches) {
  const [a,b=a] = touches
  return {x:(a.clientX+b.clientX)/2, y:(a.clientY+b.clientY)/2,
    distance:Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY)}
}
function snapshot(p) {
  return {...p, scale:scale.value, left:x.value, top:y.value}
}
function apply(from, to, amount) {
  const box = viewport.value.getBoundingClientRect()
  scale.value = Math.min(5, Math.max(1,amount))
  if (scale.value > 1) requestOriginal.value = true
  const ratio = scale.value/from.scale
  const dx = from.x-box.left-box.width/2
  const dy = from.y-box.top-box.height/2
  position(to.x-from.x + dx + (from.left-dx)*ratio, to.y-from.y + dy + (from.top-dy)*ratio)
}
function zoom(amount, event) {
  const box = viewport.value.getBoundingClientRect()
  const p = event ? point([event]) : {x:box.left+box.width/2,y:box.top+box.height/2}
  apply(snapshot(p),p,amount)
}
function wheel(e) {
  const delta = e.deltaY*(e.deltaMode ? 16 : 1)
  zoom(scale.value*Math.exp(-delta*.002),e)
}
function down(e) {
  if(e.pointerType==='touch' || e.button!==0) return
  viewport.value.setPointerCapture(e.pointerId)
  origin=snapshot(point([e]))
}
function drag(e) {
  if(!origin || e.pointerType==='touch' || !viewport.value.hasPointerCapture(e.pointerId)) return
  const p=point([e])
  if(Math.hypot(p.x-origin.x,p.y-origin.y)>4) dragging.value=true
  if(dragging.value) apply(origin,p,origin.scale)
}

function start(e) {
  origin = snapshot(point(e.touches))
}
function move(e) {
  if(!origin) return
  const p = point(e.touches)
  apply(origin,p,origin.distance ? origin.scale*p.distance/origin.distance : origin.scale)
}
function end(e) {
  if(e.touches.length) return start(e)
  if(origin && !origin.distance && origin.scale===1 && scale.value===1) {
    const dx = e.changedTouches[0].clientX-origin.x
    if(Math.abs(dx)>50 && Math.abs(dx)>Math.abs(e.changedTouches[0].clientY-origin.y))
      emit('step', dx<0 ? 1 : -1)
  }
  cancel()
}
function cancel() {
  dragging.value=false
  origin=null
}
</script>
<template>
  <div class="frame">
    <div ref="viewport" class="zoom" :class="{magnified:scale>1,dragging}"
      @wheel.prevent="wheel" @pointerdown="down" @pointermove="drag" @pointerup="cancel" @dblclick.prevent="zoom(scale===1 ? 2 : 1,$event)" @pointercancel="cancel"
      @touchstart="start" @touchmove.prevent="move" @touchend="end" @touchcancel="cancel">
      <img v-if="!loaded" :src="thumbnail" alt="" draggable="false" :style="{transform}" @load="measure">
      <img class="large" :src="src" :alt="alt" draggable="false" :style="{transform, opacity:loaded?1:0}"
        @load="measure($event); loaded=true">
      <img v-if="requestOriginal" :src="original" class="original" alt="" draggable="false"
        :style="{transform, opacity:originalReady?1:0}" @load="measure($event); originalReady=true">
    </div>
    <div class="controls" :class="{active:scale>1}">
      <button aria-label="缩小" :disabled="scale<=1" @click="zoom(scale/1.25)">−</button>
      <button aria-label="还原" @click="zoom(1)">{{Math.round(scale*100)}}%</button>
      <button aria-label="放大" :disabled="scale>=5" @click="zoom(scale*1.25)">＋</button>
    </div>
  </div>
</template>
<style scoped>
.frame{position:relative}
.zoom{position:relative;overflow:hidden;touch-action:none;height:55vh;height:min(55dvh,calc(100dvh - 220px));min-height:110px;user-select:none;cursor:zoom-in}
.zoom.magnified{cursor:grab}
.zoom.dragging{cursor:grabbing}
img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none}
.controls{position:absolute;right:8px;bottom:8px;background:#151515b8;border-radius:22px;display:flex;align-items:center}
button{border:0;color:white;background:transparent;min-width:40px;height:40px;cursor:pointer;font:20px Arial}
button:nth-child(2){font-size:13px}
button:disabled{opacity:.45;cursor:default}
@media(min-width:761px){.zoom{height:calc(100vh - 234px);height:min(78dvh,calc(100dvh - 234px))}}
@media(hover:none) and (pointer:coarse){.controls:not(.active){display:none}}
</style>

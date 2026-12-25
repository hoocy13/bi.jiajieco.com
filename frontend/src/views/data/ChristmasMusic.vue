<script setup>
import { onMounted, onUnmounted, onBeforeUnmount, ref } from 'vue'
import music from './ChristmasWaltz.wav?url'

const preference = 'christmas-vote:music'
const enabled = ref(true)
const playing = ref(false)
const player = ref(null)
const button = ref(null)
try { enabled.value = localStorage.getItem(preference) !== 'off' } catch {}

function play(event) {
  const audio = player.value
  if (!audio || !enabled.value || document.hidden || button.value?.contains(event?.target ?? null)) return
  if (!audio.paused && playing.value) return
  audio.play()?.catch(() => { if (audio.paused) playing.value = false })
}

function ready() {
  play()
  // The bridge may already exist before this lazy-loaded route mounts.
  if (!enabled.value || document.hidden || !window.WeixinJSBridge?.invoke) return
  try {
    window.WeixinJSBridge.invoke('getNetworkType', {}, () => play())
  } catch { /* A direct tap can still start playback. */ }
}
function sync() {
  if (document.hidden) player.value?.pause()
  else ready()
}
function toggle() {
  enabled.value = !playing.value
  try { localStorage.setItem(preference,enabled.value ? 'on' : 'off') } catch {}
  if (enabled.value) play()
  else player.value.pause()
}
const gestures = ['click','touchend','keydown']
onMounted(() => {
  gestures.forEach(type => document.addEventListener(type,play,true))
  document.addEventListener('WeixinJSBridgeReady',ready)
  document.addEventListener('visibilitychange',sync)
  window.addEventListener('pageshow',sync)
  ready()
})
onBeforeUnmount(() => player.value?.pause())
onUnmounted(() => {
  gestures.forEach(type => document.removeEventListener(type,play,true))
  document.removeEventListener('WeixinJSBridgeReady',ready)
  document.removeEventListener('visibilitychange',sync)
  window.removeEventListener('pageshow',sync)
})
</script>

<template>
  <audio ref="player" :src="music" loop preload="auto" playsinline
    @playing="playing=true" @pause="playing=false" @error="playing=false"/>
  <button ref="button" class="music" type="button" :aria-pressed="playing"
    :aria-label="playing?'关闭背景音乐':'开启背景音乐'" @click.stop="toggle">
    <svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <circle cx="16" cy="16" r="15" fill="#681321" fill-opacity=".38" stroke="currentColor"/>
      <path d="M13 21V11L23 9V19M13 14L23 12" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>
      <g fill="currentColor"><ellipse cx="10.5" cy="21" rx="3.4" ry="2.6"/><ellipse cx="20.5" cy="19" rx="3.4" ry="2.6"/></g>
      <path v-if="!playing" d="M6 6L26 26" stroke="currentColor" stroke-width="2.4"/>
    </svg>
    <em v-if="enabled && !playing">点按播放</em>
  </button>
</template>

<style scoped>
.music{position:absolute;right:5px;top:5px;z-index:1;display:grid;place-items:center;width:44px;height:44px;background:none;border:none;color:#ffe0a7;cursor:pointer}
.music em{position:absolute;top:38px;font:11px sans-serif;white-space:nowrap}
.music[aria-pressed=false]{color:#fff;opacity:.78}
</style>

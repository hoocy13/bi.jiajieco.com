<script setup>
defineProps({ match:Object, sides:Array, score:Function })
</script>
<template>
  <section class="lineups">
    <span v-for="(team,i) in sides" :key="i" class="lineup" :class="{ 'lost-side': match.winner && team.id && match.winner !== team.id }">
      <span class="side-score" :class="{winner:match.winner===team.id && team.id}">
        <strong>{{ team.name }}</strong><b>{{ score(match,i) }}</b>
      </span>
      <span v-for="player in team.players" :key="player.id" class="member" :title="player.role+' · '+player.name+(player.is_captain?'（队长）':'')">
        <span>{{ player.name }}</span><small class="captain-tag" v-if="player.is_captain">队长</small>
      </span>
    </span>
  </section>
</template>
<style scoped>
.lineups {
  display:grid;
  grid-template-columns:repeat(2,minmax(0,1fr));
  margin-top:5px;
  color:var(--event-control-text);
}
.lineup { padding-inline:0 8px; min-width:0 }
.lineup + .lineup { padding-inline:8px 0; border-left:1px solid var(--event-control-border) }
.side-score,.member { display:flex; align-items:center; gap:3px }
.side-score {
  justify-content:space-between;
  font-size:14px;
  line-height:20px;
  border-bottom:1px solid var(--event-control-border);
  margin-bottom:10px;
  padding-bottom:6px;
}
.side-score strong,.member > span { overflow:hidden; white-space:nowrap; text-overflow:ellipsis }
.lineups .side-score.winner { color:#32613f }
.member { font-size:13px; font-weight:500; line-height:20px; letter-spacing:.35px; color:#514652; font-family:"PingFang SC","Microsoft YaHei",sans-serif }
</style>

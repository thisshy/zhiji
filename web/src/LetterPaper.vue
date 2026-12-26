<script setup lang="ts">
import { Feather } from 'lucide-vue-next'
import { label, type Letter, type Ref as Source } from './model'
import Sources from './Sources.vue'
defineProps<{ letter: Letter; name: string }>()
defineEmits<{ jump: [item: Source] }>()
</script>
<template>
  <article class="personal-letter">
    <div class="row"><Feather :size="18" />{{ label(letter.date,true) }}</div>
    <h2>{{ letter.title }}</h2>
    <div class="letter-prose">
      <p>{{ name }}，</p>
      <p v-for="(para, index) in letter.paragraphs" :key="index">{{ para }}</p>
      <p class="signature">知己</p>
    </div>
  </article>
  <details class="footnotes">
    <summary>信里提到的 {{ letter.refs.length }} 处原话</summary>
    <Sources :refs="letter.refs" @open="$emit('jump',$event)" />
  </details>
</template>
<style scoped>
.personal-letter { padding:clamp(18px,4vw,37px); border-radius:5px 17px 5px 17px; background:color-mix(in srgb,var(--honey) 30%,var(--surface));
 border:1px solid color-mix(in srgb,var(--gold) 16%,transparent); }
.personal-letter .row { color:var(--gold); font-size:13px; }
.personal-letter h2 { font:600 clamp(22px,3vw,28px)/1.55 var(--title); margin:17px 0 24px; }
.letter-prose { font: 16px/2.1 var(--title); overflow-wrap:anywhere;
 background:repeating-linear-gradient(transparent 0 calc(2.1em - 1px),color-mix(in srgb,var(--gold) 12%,transparent) calc(2.1em - 1px) 2.1em); }
.letter-prose p { white-space:pre-wrap; margin:0; }
.letter-prose p+p { padding-top:2.1em; }
.signature { text-align:right; color:var(--teal); letter-spacing:.24em; font-weight:600; }
.footnotes { margin-top:16px; color:var(--muted); font-size:14px; }
.footnotes summary { padding:10px 0; }
</style>

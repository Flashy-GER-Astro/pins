<template>
  <section class="flex flex-col gap-3" :class="{ 'tns-card': !wizard }">
    <h2 class="tns-section-title">{{ wizard ? text.question : text.title }}</h2>
    <p class="text-sm text-content-muted">{{ text.description }}</p>
    <p v-if="enabled !== null" class="text-sm" role="status">
      {{ enabled ? text.on : text.off }}
    </p>
    <div v-if="wizard && enabled !== null" class="flex flex-wrap gap-2">
      <button type="button" class="tns-btn-secondary" :aria-pressed="enabled"
        :disabled="busy || Boolean(issuedCode)" @click="change(true)">{{ text.yes }}</button>
      <button type="button" class="tns-btn-secondary" :aria-pressed="!enabled"
        :disabled="busy || Boolean(issuedCode)" @click="change(false)">{{ text.no }}</button>
    </div>
    <button v-else-if="enabled !== null" type="button" role="switch" :aria-checked="enabled"
      class="tns-btn-secondary self-start" :disabled="busy || Boolean(issuedCode)" @click="change(!enabled)">
      {{ text.title }}
    </button>
    <div v-if="issuedCode" class="flex flex-col gap-2 rounded-control border border-line p-3" role="status">
      <p class="text-sm">{{ text.keepCode }}</p>
      <code class="break-all select-all">{{ issuedCode }}</code>
      <button type="button" class="tns-btn-primary self-start" @click="issuedCode = ''">{{ text.saved }}</button>
    </div>
    <p v-if="error" class="text-sm text-status-danger break-words" role="alert">{{ error }}</p>
    <button v-if="error && enabled === null" type="button" class="tns-btn-secondary self-start"
      :disabled="busy" @click="load">{{ text.retry }}</button>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useSettingsStore } from '@/store/settingsStore';
import api from '@/services/apiPinsService';

defineProps({ wizard: Boolean });
const emit = defineEmits(['pending']);
const { locale } = useI18n();
const settings = useSettingsStore();
const enabled = ref(null);
const issuedCode = ref('');
const busy = ref(false);
const error = ref('');
let generation = 0;

const text = computed(() => locale.value.startsWith('de') ? {
  title: 'Admin-Code-Schutz',
  question: 'Höhere Sicherheit aktivieren?',
  description: 'Mit Admin-Code müssen Änderungen an den MeLE-Systemfunktionen freigegeben werden. Ohne Code können Personen mit Zugriff auf PINS diese Einstellungen ändern.',
  on: 'Admin-Code-Schutz ist eingeschaltet.',
  off: 'Admin-Code-Schutz ist ausgeschaltet.',
  yes: 'Ja, mit Admin-Code',
  no: 'Nein, ohne Admin-Code',
  keepCode: 'Bewahre den Admin-Code auf. Du brauchst ihn auch, um den Schutz wieder auszuschalten.',
  saved: 'Code notiert',
  retry: 'Erneut versuchen',
} : {
  title: 'Admin code protection',
  question: 'Enable higher security?',
  description: 'With an admin code, changes to MeLE system functions require approval. Without a code, anyone with access to PINS can change these settings.',
  on: 'Admin code protection is on.',
  off: 'Admin code protection is off.',
  yes: 'Yes, use an admin code',
  no: 'No, continue without a code',
  keepCode: 'Keep this admin code. You also need it to turn protection off.',
  saved: 'I saved the code',
  retry: 'Try again',
});

watch(() => busy.value || Boolean(issuedCode.value), (pending) => emit('pending', pending));
watch(() => settings.connection.ip, load, { immediate: true });

async function load() {
  const request = ++generation;
  enabled.value = null;
  issuedCode.value = '';
  error.value = '';
  busy.value = true;
  try {
    const state = await api.getMeleAdminProtection();
    if (request === generation) enabled.value = state.enabled;
  } catch (failure) {
    if (request === generation) error.value = failure.message;
  } finally {
    if (request === generation) busy.value = false;
  }
}

async function change(value) {
  if (value === enabled.value || busy.value) return;
  const request = generation;
  busy.value = true;
  error.value = '';
  try {
    const state = await api.setMeleAdminProtection(value);
    if (request === generation) {
      enabled.value = state.enabled;
      issuedCode.value = state.adminCode || '';
    }
  } catch (failure) {
    if (request === generation && failure.code !== 'ERR_CANCELED') error.value = failure.message;
  } finally {
    if (request === generation) busy.value = false;
  }
}
</script>

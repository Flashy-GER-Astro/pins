<template>
  <section class="tns-card flex flex-col gap-3" :aria-busy="loading || saving">
    <h3 class="tns-section-title">{{ text.title }}</h3>
    <p class="text-sm text-content-muted">
      {{ loading ? text.loading : enabled ? text.enabled : text.disabled }}
    </p>
    <p class="text-sm text-content-muted">{{ text.help }}</p>
    <form class="flex flex-col gap-3" @submit.prevent="save(true)">
      <label class="flex flex-col gap-1">
        <span>{{ text.directory }}</span>
        <input v-model.trim="directory" class="tns-input" maxlength="1024" :disabled="saving" />
      </label>
      <label class="flex flex-col gap-1">
        <span>{{ text.password }}</span>
        <input
          v-model="password"
          class="tns-input"
          type="password"
          autocomplete="new-password"
          maxlength="128"
          :disabled="saving"
        />
      </label>
      <div class="flex flex-wrap gap-2">
        <button type="submit" class="tns-btn-primary" :disabled="loading || saving">
          {{ enabled ? text.apply : text.enable }}
        </button>
        <button
          v-if="enabled"
          type="button"
          class="tns-btn-secondary"
          :disabled="saving"
          @click="save(false)"
        >
          {{ text.disable }}
        </button>
      </div>
    </form>
    <p v-if="error" class="text-sm text-status-danger break-words" role="alert">{{ error }}</p>
    <p v-if="saving" class="text-sm text-content-muted" role="status">{{ text.saving }}</p>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import api from '@/services/apiPinsService';
import { pollJobUntilFinished } from '@/components/pins/composables/pinsJobPolling';

const { locale } = useI18n();
const text = computed(() =>
  locale.value.startsWith('de')
    ? {
        title: 'Samba-Bildfreigabe',
        loading: 'Status wird geladen …',
        enabled: 'PINS-Images ist aktiv.',
        disabled: 'PINS-Images ist inaktiv.',
        help: 'Die Freigabe ist schreibgeschützt. Melde dich mit dem MeLE-Installationskonto an.',
        directory:
          'Bildordner unterhalb des Home-Verzeichnisses (leer für bestehenden Ordner oder Standard)',
        password: 'Samba-Passwort (leer zum Beibehalten, bei Ersteinrichtung erforderlich)',
        enable: 'Freigabe aktivieren',
        apply: 'Einstellungen übernehmen',
        disable: 'Freigabe deaktivieren',
        saving: 'Samba wird eingerichtet …',
        failed: 'Die Freigabe konnte nicht geändert werden.',
      }
    : {
        title: 'Samba image share',
        loading: 'Loading status …',
        enabled: 'PINS-Images is active.',
        disabled: 'PINS-Images is inactive.',
        help: 'The share is read-only. Sign in with the MeLE installation account.',
        directory:
          'Image folder under the home directory (blank to keep the current folder or use the default)',
        password: 'Samba password (leave blank to keep it, required for first setup)',
        enable: 'Enable share',
        apply: 'Apply settings',
        disable: 'Disable share',
        saving: 'Configuring Samba …',
        failed: 'Could not change the image share.',
      }
);
const enabled = ref(false);
const directory = ref('');
const password = ref('');
const error = ref('');
const loading = ref(false);
const saving = ref(false);

async function load() {
  loading.value = true;
  try {
    const status = await api.getPinsSambaStatus();
    enabled.value = status.enabled;
  } catch (failure) {
    error.value = failure.message;
  } finally {
    loading.value = false;
  }
}

async function save(nextEnabled) {
  if (loading.value || saving.value) return;
  saving.value = true;
  error.value = '';
  try {
    const result = await api.configureMeleSamba({
      enabled: nextEnabled,
      directory: nextEnabled ? directory.value : '',
      password: nextEnabled ? password.value : '',
    });
    const job = await pollJobUntilFinished(result.jobId, {
      maxAttempts: 900,
      maxConsecutiveErrors: 3,
    });
    if (!job.success) throw new Error(job.result?.error || text.value.failed);
    await load();
  } catch (failure) {
    if (failure.code !== 'ERR_CANCELED') error.value = failure.message;
  } finally {
    password.value = '';
    saving.value = false;
  }
}

onMounted(load);
</script>

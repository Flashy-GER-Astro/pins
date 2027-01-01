<template>
  <section class="flex flex-col gap-4">
    <h2 class="text-xl font-semibold text-content">{{ text.title }}</h2>
    <label class="flex flex-col gap-1">
      <span class="text-sm text-content-muted">{{ text.channel }}</span>
      <select v-model="channel" class="tns-select" :disabled="running || starting">
        <option value="stable">Stable</option>
        <option value="prerelease">Pre-Release</option>
        <option value="manual">{{ text.manual }}</option>
      </select>
    </label>

    <dl v-if="result" class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
      <dt class="text-content-muted">{{ text.system }}</dt>
      <dd>Ubuntu {{ result.current.ubuntu }} · {{ result.current.architecture }}</dd>
      <dt class="text-content-muted">{{ text.installed }}</dt>
      <dd>{{ result.current.tag || result.current.version || '—' }}</dd>
      <template v-if="result.candidate">
        <dt class="text-content-muted">{{ text.available }}</dt>
        <dd>
          <a
            :href="result.candidate.url"
            target="_blank"
            rel="noopener"
            class="text-accent underline"
          >
            {{ result.candidate.tag }}
          </a>
          ({{ formatMiB(result.candidate.bytes) }})
        </dd>
      </template>
    </dl>

    <p v-if="result?.manualRequired" class="text-sm text-content-muted">{{ text.bootstrap }}</p>
    <p
      v-else-if="result && channel !== 'manual' && !result.candidate"
      class="text-sm text-content-muted"
    >
      {{ text.noRelease }}
    </p>
    <p v-else-if="result?.candidate && !result.updateAvailable" class="text-sm text-content-muted">
      {{ text.noUpdate }}
    </p>

    <div class="flex flex-wrap gap-2">
      <button class="tns-btn-secondary" :disabled="checking || running || starting" @click="check">
        {{ checking ? text.checking : text.check }}
      </button>
      <button
        v-if="result?.updateAvailable && !confirming && !running"
        class="tns-btn-primary"
        :disabled="starting || statusUnavailable"
        @click="confirming = true"
      >
        {{ text.install }}
      </button>
      <a
        v-if="channel === 'manual' || result?.manualRequired"
        href="https://github.com/Flashy-GER-Astro/pins/releases"
        target="_blank"
        rel="noopener"
        class="tns-btn-secondary"
        >{{ text.releases }}</a
      >
    </div>

    <div v-if="confirming" class="flex flex-col gap-2 rounded-control border border-line p-3">
      <p class="text-sm">{{ text.confirm }} ({{ result.candidate.tag }})</p>
      <div class="flex flex-wrap gap-2">
        <button class="tns-btn-secondary" @click="confirming = false">{{ text.cancel }}</button>
        <button
          class="tns-btn-primary"
          :disabled="running || starting || statusUnavailable"
          @click="install"
        >
          {{ text.install }}
        </button>
      </div>
    </div>

    <p v-if="error" role="alert" class="text-sm text-status-danger break-words">{{ error }}</p>
    <p v-if="statusUnavailable" role="status" class="text-sm text-content-muted">
      {{ text.reconnecting }}
    </p>
    <div
      v-if="job"
      role="status"
      class="flex flex-col gap-2 rounded-control bg-surface-2 p-3 text-sm"
    >
      <p class="font-medium">{{ job.tag }} · {{ phaseNames[job.phase] }}</p>
      <template v-if="job.phase === 'downloading'">
        <progress
          :value="job.bytesDownloaded"
          :max="job.bytesTotal"
          :aria-label="phaseNames.downloading"
          class="w-full accent-accent-action"
        />
        <p>{{ formatMiB(job.bytesDownloaded) }} / {{ formatMiB(job.bytesTotal) }}</p>
      </template>
      <template v-else-if="job.phase === 'installing' && job.installPercent != null">
        <progress
          :value="job.installPercent"
          max="100"
          :aria-label="phaseNames.installing"
          class="w-full accent-accent-action"
        />
        <p>{{ job.package }} · {{ Math.floor(job.installPercent) }}%</p>
      </template>
      <p v-if="job.error" class="text-status-danger break-words">{{ job.error }}</p>
      <details>
        <summary>{{ text.log }}</summary>
        <ol class="mt-1 flex flex-col gap-1">
          <li v-for="(entry, index) in job.history" :key="index">
            {{ formatTime(entry.at) }} · {{ phaseNames[entry.phase] }}
          </li>
        </ol>
        <p v-if="job.status === 'failed'" class="mt-2">
          <code>sudo journalctl -u pins-mele-update.service</code>
        </p>
      </details>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useSettingsStore } from '@/store/settingsStore';
import api from '@/services/apiPinsService';

const settings = useSettingsStore();
const { locale } = useI18n();
const german = computed(() => locale.value.startsWith('de'));
const text = computed(() =>
  german.value
    ? {
        title: 'PINS-Updates',
        channel: 'Updatekanal',
        manual: 'Manuell',
        system: 'System',
        installed: 'Installiert',
        available: 'Verfügbarer Release',
        check: 'Nach Updates suchen',
        checking: 'Suche läuft …',
        install: 'Update installieren',
        cancel: 'Abbrechen',
        confirm: 'Beende laufende Aufnahmen und Sequenzen vor der Installation. PINS startet neu.',
        releases: 'GitHub-Releases öffnen',
        bootstrap:
          'Installiere einmal ein aktuelles MeLE-Archiv per SSH, um Browser-Updates zu aktivieren.',
        noRelease: 'Für diesen Kanal und diese Ubuntu-Version gibt es keinen passenden Release.',
        noUpdate: 'In diesem Kanal steht kein neuerer Release bereit.',
        reconnecting:
          'Installationsstatus vorübergehend nicht erreichbar. Die Verbindung wird erneut geprüft.',
        log: 'Installationsverlauf',
      }
    : {
        title: 'PINS updates',
        channel: 'Update channel',
        manual: 'Manual',
        system: 'System',
        installed: 'Installed',
        available: 'Available release',
        check: 'Check for updates',
        checking: 'Checking …',
        install: 'Install update',
        cancel: 'Cancel',
        confirm: 'Stop any running captures and sequences before installing. PINS will restart.',
        releases: 'Open GitHub releases',
        bootstrap: 'Install a current MeLE archive over SSH once to enable browser updates.',
        noRelease: 'There is no matching release for this channel and Ubuntu version.',
        noUpdate: 'There is no newer release in this channel.',
        reconnecting: 'Installation status temporarily unavailable. Retrying.',
        log: 'Installation log',
      }
);
const phaseNames = computed(() =>
  german.value
    ? {
        queued: 'Vorgemerkt',
        checking: 'Release prüfen',
        downloading: 'Download',
        verifying: 'Prüfsummen kontrollieren',
        installing: 'Pakete installieren',
        restarting: 'Dienste prüfen',
        complete: 'Installiert',
        failed: 'Fehlgeschlagen',
      }
    : {
        queued: 'Queued',
        checking: 'Checking release',
        downloading: 'Downloading',
        verifying: 'Verifying checksums',
        installing: 'Installing packages',
        restarting: 'Checking services',
        complete: 'Installed',
        failed: 'Failed',
      }
);

const rig = computed(() => settings.connection.ip || window.location.hostname);
const channel = ref('stable');
const result = ref(null);
const job = ref(null);
const error = ref('');
const checking = ref(false);
const starting = ref(false);
const confirming = ref(false);
const statusUnavailable = ref(true);
const running = computed(() => job.value?.status === 'running');
let generation = 0;
let checkRequest = 0;
let pollTimer;

function formatMiB(bytes) {
  return `${(bytes / 1048576).toLocaleString(locale.value, { maximumFractionDigits: 1 })} MiB`;
}

function formatTime(seconds) {
  return new Date(seconds * 1000).toLocaleTimeString(locale.value);
}

async function check() {
  const request = ++checkRequest;
  const context = generation;
  confirming.value = false;
  result.value = null;
  error.value = '';
  checking.value = true;
  try {
    const data = await api.checkMeleUpdates(channel.value);
    if (context === generation && request === checkRequest) result.value = data;
  } catch (failure) {
    if (context === generation && request === checkRequest) error.value = failure.message;
  } finally {
    if (context === generation && request === checkRequest) checking.value = false;
  }
}

async function poll(context) {
  try {
    const { job: latest } = await api.getMeleUpdateJob();
    if (context !== generation) return;
    statusUnavailable.value = false;
    if (!latest && running.value) return;
    const finished = running.value && latest?.status === 'success';
    job.value = latest;
    if (finished) check();
  } catch {
    if (context === generation) statusUnavailable.value = true;
  } finally {
    if (context === generation) pollTimer = setTimeout(() => poll(context), 4000);
  }
}

async function install() {
  if (
    !result.value?.updateAvailable ||
    !confirming.value ||
    running.value ||
    starting.value ||
    statusUnavailable.value
  )
    return;
  const context = generation;
  const tag = result.value.candidate.tag;
  confirming.value = false;
  starting.value = true;
  error.value = '';
  try {
    const accepted = await api.installMeleUpdate(tag, channel.value);
    if (context === generation && job.value?.jobId !== accepted.jobId) {
      job.value = accepted;
    }
  } catch (failure) {
    if (context === generation && failure.code !== 'ERR_CANCELED') error.value = failure.message;
  } finally {
    if (context === generation) starting.value = false;
  }
}

watch(channel, check);
watch(
  rig,
  () => {
    clearTimeout(pollTimer);
    const context = ++generation;
    job.value = null;
    starting.value = false;
    statusUnavailable.value = true;
    poll(context);
    check();
  },
  { immediate: true }
);
onBeforeUnmount(() => {
  ++generation;
  clearTimeout(pollTimer);
});
</script>

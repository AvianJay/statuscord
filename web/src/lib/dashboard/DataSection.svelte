<script lang="ts">
	import { api } from '#lib/api.js';
	import { t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { endSession } from '#lib/session.svelte.js';

	const saver = new SaveState();
	let deleting = $state(false);
	let typed = $state('');
	let confirmInput: HTMLInputElement | undefined = $state();

	const [confirmBefore, confirmAfter = ''] = $derived(t.data.deleteConfirmLabel.split('{word}'));
	let confirmed = $derived(typed.trim().toLowerCase() === t.data.deleteWord);

	async function logout() {
		const ok = await saver.run(() => api.logout());
		if (ok) endSession(t.notices.loggedOut);
	}

	async function deleteEverything() {
		if (!confirmed) return;
		const ok = await saver.run(() => api.deleteMe(), t.notices.deleted);
		if (ok) endSession(t.notices.deleted);
	}

	function startDelete() {
		deleting = true;
		queueMicrotask(() => confirmInput?.focus());
	}
</script>

<section id="data" class="block" aria-labelledby="data-title">
	<div class="block-head">
		<h2 id="data-title">{t.dashboard.sections.data}</h2>
		<p>{t.data.lead}</p>
	</div>

	<div class="panel rows">
		<div class="row">
			<div>
				<h3>{t.data.export}</h3>
				<p class="muted small">{t.data.exportHelp}</p>
			</div>
			<a class="btn" href="/api/me/export" download="statuscord-export.json" data-sveltekit-reload>{t.data.export}</a>
		</div>
		<div class="row">
			<div>
				<h3>{t.data.logout}</h3>
				<p class="muted small">{t.data.logoutHelp}</p>
			</div>
			<button type="button" class="btn" onclick={logout} disabled={saver.saving}>{t.data.logout}</button>
		</div>
		<div class="row danger-zone">
			<div>
				<h3>{t.data.deleteTitle}</h3>
				<p class="muted small">{t.data.deleteBody}</p>
			</div>
			{#if !deleting}
				<button type="button" class="btn btn-danger" onclick={startDelete}>{t.data.deleteStart}</button>
			{/if}
		</div>
		{#if deleting}
			<form
				class="confirm"
				onsubmit={(e) => {
					e.preventDefault();
					deleteEverything();
				}}
			>
				<label for="delete-confirm">
					{confirmBefore}<strong>{t.data.deleteWord}</strong>{confirmAfter}
				</label>
				<input
					id="delete-confirm"
					type="text"
					bind:this={confirmInput}
					bind:value={typed}
					autocomplete="off"
					autocapitalize="none"
					spellcheck="false"
				/>
				<div class="actions">
					<button type="submit" class="btn btn-danger-solid" disabled={!confirmed || saver.saving}>
						{saver.saving ? t.data.deleting : t.data.deleteConfirm}
					</button>
					<button
						type="button"
						class="btn btn-quiet"
						onclick={() => {
							deleting = false;
							typed = '';
						}}>{t.common.cancel}</button
					>
				</div>
			</form>
		{/if}
		<p class="status {saver.kind}" role="status" aria-live="polite">{saver.message}</p>
	</div>
</section>

<style>
	.rows {
		display: grid;
		padding-block: 0.25rem;
	}
	.row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem 1.5rem;
		padding-block: 1rem;
		border-bottom: 1px solid var(--line);
	}
	.row > div {
		display: grid;
		gap: 0.2rem;
		flex: 1 1 18rem;
	}
	h3 {
		font-size: var(--fs-body);
	}
	.danger-zone h3 {
		color: var(--danger);
	}
	.danger-zone {
		border-bottom: 0;
	}
	.confirm {
		display: grid;
		gap: 0.6rem;
		padding: 1rem;
		margin-bottom: 0.5rem;
		border: 1px solid rgb(255 125 110 / 0.5);
		border-radius: var(--r-m);
		background: var(--danger-soft);
	}
	.confirm input {
		max-width: 20rem;
	}
	.status {
		font-size: var(--fs-small);
		color: var(--muted);
		min-height: 1.4em;
	}
	.status.saved {
		color: var(--ok);
	}
	.status.error {
		color: var(--danger);
	}
</style>

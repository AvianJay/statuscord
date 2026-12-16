<script lang="ts">
	import { api } from '#lib/api.js';
	import { fmt, formatDate, t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { loadSession, loginHref } from '#lib/session.svelte.js';
	import Lamp from '#lib/components/Lamp.svelte';
	import type { Me } from '#lib/types.js';

	let { me }: { me: Me } = $props();

	const saver = new SaveState();
	let acknowledged = $state(false);

	let on = $derived(me.public);
	let currentVersion = $derived(me.current_consent_version ?? null);
	let needsReview = $derived(on && currentVersion !== null && me.consent_version !== currentVersion);

	async function start() {
		if (!acknowledged) return;
		const ok = await saver.run(async () => {
			await api.setPublication(true, true);
			await loadSession(true);
		}, needsReview ? t.publication.reconfirmed : t.publication.started);
		if (ok) acknowledged = false;
	}

	async function stop() {
		await saver.run(async () => {
			await api.setPublication(false, false);
			await loadSession(true);
		}, t.publication.stopped);
	}
</script>

<section id="publication" class="publication" class:on aria-labelledby="publication-title">
	<div class="top">
		<Lamp {on} />
		<div class="headline">
			<h2 id="publication-title">{on ? t.publication.onTitle : t.publication.offTitle}</h2>
			<p class="lead">{on ? t.publication.onLead : t.publication.offLead}</p>
			{#if on && me.consented_at}
				<p class="small muted">{fmt(t.publication.since, { date: formatDate(me.consented_at) })}</p>
			{/if}
		</div>
	</div>

	{#if needsReview}
		<div class="callout warn" role="note">
			<strong>{t.publication.reviewTitle}</strong>
			<p>
				{me.consent_version
					? fmt(t.publication.reviewBody, { old: me.consent_version })
					: t.publication.reviewNever}
			</p>
		</div>
	{/if}

	<div class="columns">
		<div class="what">
			<h3>{t.publication.whatTitle}</h3>
			<dl>
				{#each t.publication.what as [term, detail] (term)}
					<div>
						<dt>{term}</dt>
						<dd>{detail}</dd>
					</div>
				{/each}
			</dl>
			<p class="small muted">{t.publication.whatHint}</p>
		</div>

		<div class="server">
			<h3>{t.publication.serverTitle}</h3>
			<p>{t.publication.serverBody}</p>
			{#if me.home_guild_invite || me.auto_join_available}
				<div class="actions">
					{#if me.home_guild_invite}
						<a class="btn" href={me.home_guild_invite} target="_blank" rel="noopener noreferrer">
							{t.publication.invite}
						</a>
					{/if}
					{#if me.auto_join_available}
						<a class="btn" href={loginHref('/dashboard', true)} data-sveltekit-reload>{t.publication.autoJoin}</a>
					{/if}
				</div>
				{#if me.auto_join_available}<p class="small muted">{t.publication.autoJoinNote}</p>{/if}
			{/if}
			<p class="observed" class:yes={on && me.presence_observed}>
				<span class="dot" aria-hidden="true"></span>
				{#if !on}
					{t.publication.observedOff}
				{:else if me.presence_observed}
					{t.publication.observedYes}
				{:else}
					{t.publication.observedNo}
				{/if}
			</p>
		</div>
	</div>

	<div class="decision">
		{#if !on || needsReview}
			<label class="ack">
				<input type="checkbox" bind:checked={acknowledged} aria-describedby="consent-version" />
				<span>{t.publication.acknowledge}</span>
			</label>
			{#if currentVersion}
				<p class="version small" id="consent-version">{fmt(t.publication.noticeVersion, { version: currentVersion })}</p>
			{/if}
		{/if}
		<div class="actions">
			{#if !on}
				<button type="button" class="btn btn-primary" disabled={!acknowledged || saver.saving} onclick={start}>
					{t.publication.start}
				</button>
			{:else}
				{#if needsReview}
					<button type="button" class="btn btn-primary" disabled={!acknowledged || saver.saving} onclick={start}>
						{t.publication.reconfirm}
					</button>
				{/if}
				<button type="button" class="btn" disabled={saver.saving} onclick={stop}>{t.publication.stop}</button>
			{/if}
		</div>
		<p class="status {saver.kind}" role="status" aria-live="polite">{saver.message}</p>
	</div>
</section>

<style>
	.publication {
		display: grid;
		gap: 1.5rem;
		padding: 1.25rem;
		border: 1px solid var(--line-strong);
		border-radius: var(--r-l);
		background:
			radial-gradient(120% 80% at 0% 0%, rgb(255 255 255 / 0.035), transparent 60%),
			var(--panel);
		transition:
			border-color 700ms var(--ease),
			background 700ms var(--ease);
	}
	.publication.on {
		border-color: rgb(255 181 71 / 0.55);
		background:
			radial-gradient(110% 90% at 0% 0%, rgb(255 170 60 / 0.12), transparent 55%),
			var(--panel);
	}
	@media (min-width: 40rem) {
		.publication {
			padding: 1.75rem 2rem;
		}
	}
	.top {
		display: flex;
		gap: 1.25rem;
		align-items: flex-start;
	}
	.headline {
		display: grid;
		gap: 0.45rem;
		min-width: 0;
	}
	h2 {
		font-size: var(--fs-display);
		font-weight: 800;
		letter-spacing: -0.025em;
		line-height: 1.05;
	}
	.lead {
		font-size: 1.0625rem;
		max-width: 34rem;
	}
	.columns {
		display: grid;
		gap: 1.5rem;
	}
	@media (min-width: 52rem) {
		.columns {
			grid-template-columns: 1.25fr 1fr;
			gap: 2rem;
		}
	}
	.what,
	.server {
		display: grid;
		gap: 0.75rem;
		align-content: start;
	}
	dl {
		margin: 0;
		display: grid;
		gap: 0;
		border-top: 1px solid var(--line);
	}
	dl > div {
		display: grid;
		gap: 0.1rem;
		padding-block: 0.55rem;
		border-bottom: 1px solid var(--line);
	}
	@media (min-width: 30rem) {
		dl > div {
			grid-template-columns: 11rem 1fr;
			gap: 1rem;
		}
	}
	dt {
		font-weight: 650;
	}
	dd {
		margin: 0;
		color: var(--muted);
	}
	.server > p:not(.small):not(.observed) {
		color: var(--muted);
	}
	.observed {
		display: flex;
		gap: 0.6rem;
		align-items: baseline;
		padding: 0.7rem 0.85rem;
		border-radius: var(--r-m);
		background: var(--ground-deep);
		color: var(--muted);
		font-size: var(--fs-small);
	}
	.observed .dot {
		flex: none;
		width: 0.6rem;
		height: 0.6rem;
		border-radius: 50%;
		background: var(--faint);
		transform: translateY(0.05rem);
	}
	.observed.yes {
		color: var(--text);
	}
	.observed.yes .dot {
		background: var(--ok);
		box-shadow: 0 0 0 3px var(--ok-soft);
	}
	.decision {
		display: grid;
		gap: 0.85rem;
		padding-top: 1.25rem;
		border-top: 1px solid var(--line);
	}
	.ack {
		display: flex;
		gap: 0.75rem;
		align-items: flex-start;
		max-width: 40rem;
		font-weight: 650;
		cursor: pointer;
	}
	.ack input {
		margin-top: 0.15rem;
	}
	.version {
		color: var(--faint);
		margin-top: -0.4rem;
		padding-left: 2rem;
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

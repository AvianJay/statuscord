<script lang="ts">
	import { untrack } from 'svelte';
	import { api } from '#lib/api.js';
	import { badgeOption, familyLabel } from '#lib/i18n/backend.js';
	import { fmt, t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { clone, same, session } from '#lib/session.svelte.js';
	import {
		charCount,
		hasProfileErrors,
		LIMITS,
		normalizeProfile,
		profileErrors
	} from '#lib/validation.js';
	import ColorField from '#lib/components/ColorField.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import SaveBar from '#lib/components/SaveBar.svelte';
	import type { DeclarableBadge, Me, ProfileOverrides } from '#lib/types.js';

	let { me }: { me: Me } = $props();

	const saver = new SaveState();
	let imported = $derived(me.profile_import?.profile ?? me.profile_import);
	let draft = $state<ProfileOverrides>(untrack(() => clone(me.profile)));
	let dirty = $derived(!same(normalizeProfile(draft), me.profile));
	let errors = $derived(profileErrors(draft));
	let invalid = $derived(hasProfileErrors(errors));
	let showErrors = $state(false);

	let badgeFamilies = $derived.by(() => {
		const groups = new Map<string, DeclarableBadge[]>();
		for (const b of me.declarable_badges) {
			const list = groups.get(b.family ?? 'other') ?? [];
			list.push(b);
			groups.set(b.family ?? 'other', list);
		}
		return [...groups.entries()];
	});

	function toggleBadge(id: string, on: boolean) {
		draft.declared_badges = on
			? [...draft.declared_badges, id]
			: draft.declared_badges.filter((b) => b !== id);
	}

	function addLink() {
		if (draft.links.length < LIMITS.links) draft.links = [...draft.links, { label: '', url: 'https://' }];
	}

	function removeLink(i: number) {
		draft.links = draft.links.filter((_, idx) => idx !== i);
	}

	async function save() {
		if (invalid) {
			showErrors = true;
			saver.fail(t.profile.errors.fix);
			return;
		}
		await saver.run(async () => {
			const saved = await api.putProfile(normalizeProfile(draft));
			if (session.me) session.me.profile = saved;
			draft = clone(saved);
			showErrors = false;
		});
	}

	function discard() {
		draft = clone(me.profile);
		showErrors = false;
		saver.reset();
	}
</script>

<section id="profile" class="block" aria-labelledby="profile-title">
	<div class="block-head">
		<h2 id="profile-title">{t.dashboard.sections.profile}</h2>
		<p>{t.profile.lead}</p>
	</div>

	<div class="panel">
		<p class="own-info" id="profile-notice">
			<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"
				><circle cx="10" cy="10" r="8.5" fill="none" stroke="currentColor" stroke-width="1.6" /><path
					d="M10 9v5M10 6.2v.1"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
				/></svg
			>
			{t.profile.notice}
		</p>

		<div class="grid" aria-describedby="profile-notice">
			<div class="field">
				<label for="pf-name">{t.profile.displayName}</label>
				<input
					id="pf-name"
					type="text"
					bind:value={() => draft.display_name ?? '', (v) => (draft.display_name = v)}
					maxlength={LIMITS.displayName + 8}
					autocomplete="off"
					aria-invalid={showErrors && errors.display_name ? 'true' : undefined}
					aria-describedby="pf-name-hint"
				/>
				<p class="hint" id="pf-name-hint">
					{fmt(t.profile.displayNameHelp, { name: me.user.display_name })}
					<span class="count" class:over={errors.display_name}
						>{fmt(t.common.charCount, { count: charCount(draft.display_name), max: LIMITS.displayName })}</span
					>
				</p>
			</div>

			<div class="field">
				<label for="pf-pronouns">{t.profile.pronouns}</label>
				<input
					id="pf-pronouns"
					type="text"
					bind:value={() => draft.pronouns ?? '', (v) => (draft.pronouns = v)}
					placeholder={typeof imported?.pronouns === 'string' ? imported.pronouns : t.profile.pronounsPlaceholder}
					maxlength={LIMITS.pronouns + 8}
					autocomplete="off"
					aria-invalid={showErrors && errors.pronouns ? 'true' : undefined}
					aria-describedby="pf-pronouns-count"
				/>
				<p class="hint" id="pf-pronouns-count">
					<span class="count" class:over={errors.pronouns}
						>{fmt(t.common.charCount, { count: charCount(draft.pronouns), max: LIMITS.pronouns })}</span
					>
				</p>
			</div>

			<div class="field wide">
				<label for="pf-bio">{t.profile.bio}</label>
				<textarea
					id="pf-bio"
					placeholder={typeof imported?.bio === 'string' ? imported.bio : ''}
					bind:value={() => draft.bio ?? '', (v) => (draft.bio = v)}
					rows="5"
					aria-invalid={errors.bio ? 'true' : undefined}
					aria-describedby="pf-bio-hint pf-bio-count"
				></textarea>
				<p class="hint row-between">
					<span id="pf-bio-hint">{t.profile.bioHelp}</span>
					<span class="count" class:over={errors.bio} id="pf-bio-count" aria-live="polite"
						>{fmt(t.common.charCount, { count: charCount(draft.bio), max: LIMITS.bio })}</span
					>
				</p>
			</div>
		</div>

		<div class="sub">
			<h3>{t.profile.colors}</h3>
			<p class="hint">{t.profile.colorsHelp}</p>
			<div class="colors">
				<ColorField label={t.profile.accentColor} bind:value={draft.accent_color} />
				<ColorField label={t.profile.themePrimary} bind:value={draft.theme_primary_color} fallback="#1b3a45" />
				<ColorField label={t.profile.themeAccent} bind:value={draft.theme_accent_color} fallback="#6fdcae" />
			</div>
		</div>

		<div class="sub">
			<h3>{t.profile.links}</h3>
			<p class="hint">{fmt(t.profile.linksHelp, { max: LIMITS.links })}</p>
			{#if draft.links.length}
				<ol class="links">
					{#each draft.links as link, i (i)}
						{@const err = errors.links[i]}
						<li>
							<fieldset>
								<legend class="visually-hidden">{fmt(t.profile.linkN, { n: i + 1 })}</legend>
								<div class="field">
									<label for="pf-link-label-{i}">{t.profile.linkLabel}</label>
									<input
										id="pf-link-label-{i}"
										type="text"
										bind:value={link.label}
										maxlength={LIMITS.linkLabel}
										placeholder={t.profile.linkLabelPlaceholder}
										aria-invalid={showErrors && err?.label ? 'true' : undefined}
									/>
								</div>
								<div class="field">
									<label for="pf-link-url-{i}">{t.profile.linkUrl}</label>
									<input
										id="pf-link-url-{i}"
										type="url"
										inputmode="url"
										bind:value={link.url}
										maxlength={LIMITS.linkUrl}
										placeholder={t.profile.linkUrlPlaceholder}
										autocomplete="url"
										spellcheck="false"
										aria-invalid={showErrors && err?.url ? 'true' : undefined}
										aria-describedby={showErrors && err?.url ? `pf-link-err-${i}` : undefined}
									/>
								</div>
								<button
									type="button"
									class="btn btn-quiet remove"
									onclick={() => removeLink(i)}
									aria-label={fmt(t.profile.removeLink, { n: i + 1 })}>{t.common.remove}</button
								>
							</fieldset>
							{#if showErrors && (err?.label || err?.url)}
								<p class="error small" id="pf-link-err-{i}">
									{err.label ? t.profile.errors.linkLabel : ''}
									{err.url ? t.profile.errors.linkUrl : ''}
								</p>
							{/if}
						</li>
					{/each}
				</ol>
			{/if}
			<button type="button" class="btn" onclick={addLink} disabled={draft.links.length >= LIMITS.links}>
				{t.profile.addLink}
			</button>
		</div>

		<div class="sub">
			<h3>{t.profile.badges}</h3>
			<p class="callout warn small" role="note">{t.profile.badgesWarning}</p>
			{#if badgeFamilies.length === 0}
				<p class="hint">{t.profile.badgesNone}</p>
			{:else}
				<p class="hint" aria-live="polite">
					{fmt(t.profile.badgesCount, { count: draft.declared_badges.length, max: LIMITS.declaredBadges })}
				</p>
				{#each badgeFamilies as [family, badges] (family)}
					<fieldset class="family">
						<legend>{familyLabel(family, family === 'other' ? t.profile.badges : family)}</legend>
						<div class="badges">
							{#each badges as badge (badge.id)}
								{@const checked = draft.declared_badges.includes(badge.id)}
								<label class="badge" class:checked>
									<input
										type="checkbox"
										{checked}
										disabled={!checked && draft.declared_badges.length >= LIMITS.declaredBadges}
										onchange={(e) => toggleBadge(badge.id, e.currentTarget.checked)}
									/>
									{#if badge.icon_url}
										<img src={badge.icon_url} alt="" width="22" height="22" loading="lazy" referrerpolicy="no-referrer" />
									{/if}
									<span title={badge.name}>{badgeOption(badge.id, badge.name)}</span>
								</label>
							{/each}
						</div>
					</fieldset>
				{/each}
			{/if}
		</div>

		<div class="sub">
			<Switch
				label={t.profile.accountAge}
				description={t.profile.accountAgeHelp}
				bind:checked={draft.show_account_age_badge}
			/>
		</div>

		<SaveBar {saver} {dirty} label={t.profile.save} onsave={save} ondiscard={discard} />
	</div>
</section>

<style>
	.own-info {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		margin-bottom: 1.25rem;
		padding: 0.6rem 0.85rem;
		border-left: 3px solid var(--signal);
		border-radius: 0 var(--r-s) var(--r-s) 0;
		background: var(--signal-soft);
		font-weight: 650;
	}
	.own-info svg {
		flex: none;
		color: var(--signal-strong);
	}
	.grid {
		display: grid;
		gap: 1.1rem;
	}
	@media (min-width: 40rem) {
		.grid {
			grid-template-columns: 1fr 1fr;
		}
		.wide {
			grid-column: 1 / -1;
		}
	}
	.count {
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
		margin-left: 0.35rem;
	}
	.count.over {
		color: var(--danger);
		font-weight: 700;
	}
	.row-between {
		display: flex;
		justify-content: space-between;
		gap: 1rem;
	}
	.sub {
		display: grid;
		gap: 0.6rem;
		margin-top: 1.5rem;
		padding-top: 1.25rem;
		border-top: 1px solid var(--line);
	}
	.hint {
		color: var(--muted);
		font-size: var(--fs-small);
	}
	.colors {
		display: grid;
		gap: 0 1.5rem;
	}
	@media (min-width: 52rem) {
		.colors {
			grid-template-columns: repeat(3, 1fr);
		}
	}
	.links {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: 0.75rem;
	}
	.links fieldset {
		margin: 0;
		border: 1px solid var(--line);
		border-radius: var(--r-m);
		padding: 0.75rem;
		display: grid;
		gap: 0.6rem;
		min-width: 0;
	}
	@media (min-width: 40rem) {
		.links fieldset {
			grid-template-columns: 12rem 1fr auto;
			align-items: end;
		}
	}
	.remove {
		justify-self: start;
	}
	.error {
		color: var(--danger);
		margin-top: 0.3rem;
	}
	.family {
		margin: 0.25rem 0 0;
		padding: 0;
		border: 0;
		min-width: 0;
	}
	.family legend {
		padding: 0;
		margin-bottom: 0.4rem;
		font-weight: 650;
		color: var(--muted);
		font-size: var(--fs-small);
	}
	.badges {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem;
	}
	.badge {
		display: inline-flex;
		align-items: center;
		gap: 0.5rem;
		min-height: 2.75rem;
		padding: 0.35rem 0.8rem 0.35rem 0.6rem;
		border: 1px solid var(--line-strong);
		border-radius: var(--r-m);
		background: var(--ground-deep);
		cursor: pointer;
		font-size: var(--fs-small);
	}
	.badge.checked {
		border-color: var(--signal);
		background: var(--signal-soft);
	}
	.badge img {
		width: 22px;
		height: 22px;
		object-fit: contain;
	}
	.badge:has(input:disabled) {
		opacity: 0.5;
		cursor: not-allowed;
	}
	.badge:has(input:focus-visible) {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}
</style>

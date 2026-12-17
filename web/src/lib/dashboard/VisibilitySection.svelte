<script lang="ts">
	import { untrack } from 'svelte';
	import { api } from '#lib/api.js';
	import { t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { clone, same, session } from '#lib/session.svelte.js';
	import { isApplicationId, LIMITS } from '#lib/validation.js';
	import Switch from '#lib/components/Switch.svelte';
	import ListEditor from '#lib/components/ListEditor.svelte';
	import SaveBar from '#lib/components/SaveBar.svelte';
	import type { Me, Visibility, VisibilityFlag } from '#lib/types.js';

	let { me }: { me: Me } = $props();

	const saver = new SaveState();
	let draft = $state<Visibility>(untrack(() => clone(me.visibility)));
	let dirty = $derived(!same(draft, me.visibility));

	const presence: VisibilityFlag[] = [
		'status',
		'platforms',
		'custom_status',
		'activities',
		'activity_details',
		'activity_timestamps',
		'spotify'
	];
	const profile: VisibilityFlag[] = [
		'banner',
		'avatar_decoration',
		'nameplate',
		'profile_effect',
		'profile_frame',
		'primary_guild',
		'badges',
		'bio',
		'pronouns',
		'links'
	];
	const dependsOnActivities = new Set<VisibilityFlag>(['activity_details', 'activity_timestamps']);

	function field(key: VisibilityFlag): [string, string] {
		return t.visibility.fields[key] ?? [key, ''];
	}

	async function save() {
		await saver.run(async () => {
			const saved = await api.putVisibility(clone(draft));
			if (session.me) session.me.visibility = saved;
			draft = clone(saved);
		});
	}

	function discard() {
		draft = clone(me.visibility);
		saver.reset();
	}
</script>

<section id="visibility" class="block" aria-labelledby="visibility-title">
	<div class="block-head">
		<h2 id="visibility-title">{t.dashboard.sections.visibility}</h2>
		<p>{t.visibility.lead}</p>
	</div>

	<div class="panel">
		<div class="groups">
			<fieldset>
				<legend><h3>{t.visibility.groups.presence}</h3></legend>
				<div class="rows">
					{#each presence as key (key)}
						{@const [label, description] = field(key)}
						{@const blocked = dependsOnActivities.has(key) && !draft.activities}
						<Switch
							{label}
							{description}
							bind:checked={draft[key]}
							disabled={blocked}
							note={blocked ? t.visibility.needsActivities : ''}
						/>
					{/each}
					<ListEditor
						label={t.visibility.hiddenApps}
						help={t.visibility.hiddenAppsHelp}
						placeholder={t.visibility.hiddenAppsPlaceholder}
						bind:items={draft.hidden_application_ids}
						max={LIMITS.hiddenList}
						maxLength={20}
						inputmode="numeric"
						validate={(v) => (isApplicationId(v) ? null : t.visibility.hiddenAppsInvalid)}
					/>
					<ListEditor
						label={t.visibility.hiddenNames}
						help={t.visibility.hiddenNamesHelp}
						placeholder={t.visibility.hiddenNamesPlaceholder}
						bind:items={draft.hidden_activity_names}
						max={LIMITS.hiddenList}
						maxLength={LIMITS.hiddenName}
					/>
				</div>
			</fieldset>

			<div class="side">
				<fieldset>
					<legend><h3>{t.visibility.groups.profile}</h3></legend>
					<div class="rows">
						{#each profile as key (key)}
							{@const [label, description] = field(key)}
							<Switch {label} {description} bind:checked={draft[key]} />
						{/each}
					</div>
				</fieldset>
				<fieldset>
					<legend><h3>{t.visibility.groups.data}</h3></legend>
					<div class="rows">
						<Switch label={field('kv')[0]} description={field('kv')[1]} bind:checked={draft.kv} />
					</div>
				</fieldset>
			</div>
		</div>

		<SaveBar {saver} {dirty} label={t.visibility.save} onsave={save} ondiscard={discard} />
	</div>
</section>

<style>
	.groups {
		display: grid;
		gap: 1.5rem;
	}
	@media (min-width: 60rem) {
		.groups {
			grid-template-columns: 1fr 1fr;
			gap: 2.5rem;
		}
	}
	.side {
		display: grid;
		gap: 1.5rem;
		align-content: start;
	}
	fieldset {
		margin: 0;
		padding: 0;
		border: 0;
		min-width: 0;
	}
	legend {
		padding: 0;
		margin-bottom: 0.25rem;
	}
	legend h3 {
		color: var(--signal-strong);
		font-size: var(--fs-body);
	}
	.rows > :global(*) {
		border-bottom: 1px solid var(--line);
	}
	.rows > :global(*:last-child) {
		border-bottom: 0;
	}
</style>

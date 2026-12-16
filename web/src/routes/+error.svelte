<script lang="ts">
	import { page } from '$app/state';
	import { t } from '#lib/i18n/index.js';
</script>

<svelte:head>
	<title>{t.meta.notFoundTitle}</title>
</svelte:head>

<div class="page">
	<section class="missing">
		<p class="code" aria-hidden="true">{page.status}</p>
		<h1>{page.status === 404 ? t.notFound.title : page.error?.message}</h1>
		<p class="muted">{t.notFound.body}</p>
		<p><a class="btn btn-primary" href="/dashboard">{t.notFound.back}</a></p>
	</section>
</div>

<style>
	.missing {
		display: grid;
		gap: 1rem;
		justify-items: start;
		padding-block: 3rem;
		max-width: 36rem;
	}
	.code {
		font-size: 4rem;
		font-weight: 800;
		line-height: 1;
		color: var(--line-strong);
		letter-spacing: -0.04em;
	}
</style>

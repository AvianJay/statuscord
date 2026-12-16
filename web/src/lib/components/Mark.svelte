<script lang="ts">
	let { size = 28 }: { size?: number } = $props();
</script>

<!-- Statuscord mark: a signal source with two arcs. Not derived from any Discord artwork. -->
<svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
	<rect width="32" height="32" rx="8" fill="#12232a" stroke="#36596a" />
	<circle cx="16" cy="16" r="4.5" fill="#ffb547" />
	<path
		d="M9.6 22.4a9 9 0 0 1 0-12.8M22.4 9.6a9 9 0 0 1 0 12.8"
		fill="none"
		stroke="#ffb547"
		stroke-width="2.4"
		stroke-linecap="round"
	/>
</svg>

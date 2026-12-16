// Every user-facing string of the dashboard and Card Studio lives here, so translations
// (zh-TW first) can be added as sibling files with the same shape. Placeholders use `{name}`
// and are filled with `fmt()` from ./index.ts.

export const en = {
	meta: {
		dashboardTitle: 'Statuscord dashboard',
		studioTitle: 'Statuscord Card Studio',
		notFoundTitle: 'Page not found – Statuscord'
	},
	brand: {
		name: 'Statuscord',
		tagline: 'Your presence. Everywhere.'
	},
	nav: {
		label: 'Main',
		dashboard: 'Dashboard',
		studio: 'Card Studio',
		home: 'Statuscord home',
		skip: 'Skip to content',
		signedInAs: 'Signed in as {name}',
		sections: 'On this page'
	},
	footer: {
		label: 'Footer',
		github: 'GitHub',
		api: 'API',
		privacy: 'Privacy',
		legal: 'Legal',
		unaffiliated: 'Not affiliated with Discord.'
	},
	common: {
		save: 'Save',
		saving: 'Saving…',
		saved: 'Saved',
		discard: 'Discard changes',
		unsaved: 'Unsaved changes',
		retry: 'Try again',
		remove: 'Remove',
		add: 'Add',
		cancel: 'Cancel',
		copy: 'Copy',
		copied: 'Copied',
		copyFailed: 'Select the text and copy it manually.',
		copyLabel: 'Copy {what}',
		loading: 'Loading your settings…',
		errorPrefix: 'Couldn’t save: {message}',
		networkError: 'Statuscord didn’t respond. Check your connection and try again.',
		charCount: '{count} / {max}',
		optional: 'optional',
		on: 'On',
		off: 'Off',
		moveUp: 'Move up',
		moveDown: 'Move down',
		openInNewTab: '{label} (opens in a new tab)'
	},
	errors: {
		loadFailed: 'Your settings couldn’t be loaded.',
		sessionExpired: 'Your session ended. Log in again to continue.',
		forbidden: 'This page was open too long. Reload it and try again.',
		rateLimited: 'Too many changes at once. Wait a moment and try again.'
	},
	landing: {
		title: 'Your presence. Everywhere.',
		lead:
			'Statuscord turns your Discord status, activities and Spotify into a live profile card, an embeddable widget and a Lanyard-compatible API.',
		points: [
			'Nothing is public until you switch publishing on, and you can switch it off with one click.',
			'Choose exactly which fields are shown: status, devices, activities, Spotify, profile details.',
			'Design your card in the Card Studio and embed it in a README, a website or a stream overlay.'
		],
		login: 'Log in with Discord',
		loginNote:
			'Logging in imports your Discord profile. It doesn’t publish anything.',
		studioLead: 'Log in to design your profile card.'
	},
	notices: {
		joined: 'You’ve been added to the Statuscord server.',
		joinFailed: 'Statuscord couldn’t add you to the server. Use the invite link instead.',
		loggedOut: 'You’re logged out.',
		deleted: 'Your Statuscord data was deleted.',
		dismiss: 'Dismiss'
	},
	dashboard: {
		heading: 'Dashboard',
		greeting: 'Hi, {name}.',
		sections: {
			publication: 'Publishing',
			visibility: 'Visibility',
			profile: 'Profile',
			slug: 'Profile URL',
			integrations: 'Embeds & API',
			apiKey: 'API key',
			data: 'Your data'
		}
	},
	importer: {
		title: 'Profile import',
		lead: 'Bring in extra badges, profile colors and more. Only the fields you pick are shared.',
		method: 'Export from Discord Web',
		how: 'Open your own profile on discord.com, then review this optional script before running it in DevTools. It copies JSON locally. Never paste a login token or a full API response.',
		limits: 'Open your Badge Directory first to include earned badges. The script runs locally; you can paste the result or open its JSON file.',
		catalog: 'Include badge catalog metadata',
		assets: 'Inspect equipped assets on Discord’s CDN (up to 32 downloads)',
		copy: 'Copy self-export script',
		paste: 'Paste your version 1 or 2 export',
		open: 'Open a JSON export',
		omit: 'Exclude item',
		review: 'Review on this device',
		select: 'Choose what to import',
		warning: 'Saving replaces your previous import. Selected fields are user-provided and may appear immediately on a published profile. Profile edits take priority; removing an edit restores the imported value.',
		visibility: 'Only displayed badges appear on your profile. Badge visibility also controls Nitro and boost. Link visibility controls connections. Profile edits take priority over imported values.',
		account: 'This export does not match your signed-in Discord account.',
		invalid: 'Invalid or unsupported export. Only use the versioned, allowlisted profile JSON.',
		oversize: 'That export exceeds 96 KiB.',
		save: 'Import selected fields',
		saved: 'Imported fields saved.',
		savedFields: 'View saved import',
		remove: 'Delete imported data',
		removed: 'Import deleted. Your layout and other settings are unchanged.',
		fields: {
			bio: 'Bio', pronouns: 'Pronouns', theme_colors: 'Theme colors', badges: 'Badges',
			nitro: 'Nitro history', boost: 'Boost history', cosmetics: 'Cosmetics',
			connected_accounts: 'Connected accounts', links: 'Links',
			identity: 'Discord names (private)', avatar: 'Avatar', banner: 'Banner', accent_color: 'Accent color',
			appearance: 'Display name style', clan_badge: 'Guild tag and badge',
			avatar_decoration: 'Avatar decoration', nameplate: 'Nameplate',
			profile_effect: 'Profile effect', profile_frame: 'Profile frame', collectibles: 'Other equipped items',
			connections: 'Public connections', badge_directory: 'Badge directory (private)',
			assets: 'Asset references (private)', generated_at: 'Export date (private)', source: 'Client build (private)'
		}
	},
	builder: {
		title: 'Profile builder',
		lead: 'Design the preview people see when they share your profile link on Discord. Your card design and profile data stay separate.',
		order: 'Module order',
		priority: 'Move important modules up. When space runs out, identity gets first priority, then the rest in order.',
		modules: {
			banner: 'Banner', identity: 'Identity', platforms: 'Status & devices', badges: 'Badges', bio: 'Bio',
			custom_status: 'Custom status', activities: 'Activities & Spotify', markdown: 'Custom text', links: 'Link buttons',
			connections: 'Connected accounts'
		},
		avatar: 'Show avatar with identity',
		colors: 'Accent override',
		choose: 'Choose and reorder',
		all: 'Follow profile automatically',
		maxBadges: 'Max badges',
		maxActivities: 'Max activities',
		empty: 'No matching entries right now. Save your profile or visibility changes first.',
		links: 'Add up to four HTTPS links. The Discord button always comes first. Extra profile links fill remaining slots.',
		profileLinks: 'Include visible profile links',
		connectionIconsOnly: 'Show connected accounts as icon-only buttons',
		emoji: 'Emoji',
		text: 'Custom Markdown',
		textHelp: 'Supports emphasis, headers, inline code, spoilers and HTTPS links. Hiding Bio also hides this text.',
		preview: 'Live preview',
		note: 'Uses saved visibility. Markdown, app emoji and spacing may look different in Discord.',
		fallback: 'Nothing visible. Discord will use the standard Open Graph preview.',
		count: '{bytes} / 3,000 bytes · {components} / 40 components · {media} / 10 gallery items',
		reduced: 'Reduced to fit: {modules}',
		omitted: 'Omitted to fit: {modules}',
		refresh: 'Refresh presence',
		save: 'Save link preview',
		reset: 'Reset to defaults',
		export: 'Export layout',
		import: 'Import layout',
		invalid: 'Choose a version 1 layout JSON file, up to 24 KiB.',
		loading: 'Updating preview…',
		review: 'Layout loaded. Review it before saving.'
	},
	publication: {
		offTitle: 'Publishing is off',
		onTitle: 'Publishing is on',
		offLead:
			'Your profile, card and presence aren’t available publicly. Previously shared previews may remain cached.',
		onLead: 'Anyone with your profile link or Discord user ID can see the fields you leave visible.',
		lampOff: 'Off air',
		lampOn: 'On air',
		whatTitle: 'What becomes public when you publish',
		what: [
			['Online status', 'online, idle, do not disturb or offline'],
			['Devices', 'the status of each device Discord reports, such as desktop, mobile, web or VR'],
			['Custom status', 'its text and emoji'],
			['Activities and Rich Presence', 'games and apps, with details, party size, artwork and timestamps'],
			['Spotify', 'the song, artist, album and album art while you listen'],
			[
				'Profile',
				'banner, cosmetics, server tag, badges, bio, pronouns, links, custom preview text and any extra profile fields you choose to import'
			],
			['Key-value data', 'anything you store through the API with your API key']
		] as [string, string][],
		whatHint: 'Your Discord ID, username, display name, avatar, account creation date and styling are public while publishing is on. Choose which other fields to share under Visibility. Third-party previews may remain cached after you stop publishing.',
		serverTitle: 'The Statuscord server',
		serverBody:
			'Discord only shows presence to bots in a shared server, so Statuscord can only see your presence while you’re a member of the Statuscord server. Joining the server alone never publishes anything: only this switch does.',
		invite: 'Open the server invite',
		autoJoin: 'Add me to the server',
		autoJoinNote: 'You’ll log in with Discord again and approve joining the server.',
		observedYes: 'Statuscord can see your presence right now.',
		observedNo:
			'Statuscord can’t see your presence yet. Join the server and make sure you’re not set to Invisible.',
		observedOff: 'Presence is only collected while publishing is on.',
		acknowledge:
			'I understand that the information listed above becomes publicly visible to anyone, until I switch publishing off.',
		noticeVersion: 'Publication notice, version {version}',
		start: 'Start publishing',
		stop: 'Stop publishing',
		started: 'Publishing started.',
		stopped: 'Publishing stopped. Your presence is no longer collected or shown.',
		since: 'Published since {date}.',
		reviewTitle: 'The publication notice changed',
		reviewBody:
			'You agreed to version {old}. Read the updated list above and confirm again to keep publishing.',
		reviewNever: 'You haven’t confirmed the current publication notice yet.',
		reconfirm: 'Confirm and keep publishing',
		reconfirmed: 'Thanks, your confirmation is up to date.'
	},
	visibility: {
		lead: 'Choose what your public profile, card and API show. Hidden fields are removed before anything leaves Statuscord.',
		groups: {
			presence: 'Presence',
			profile: 'Profile',
			data: 'Data'
		},
		fields: {
			status: ['Online status', 'Online, idle, do not disturb or offline.'],
			platforms: ['Devices', 'Which devices you’re active on.'],
			custom_status: ['Custom status', 'Your status text and emoji.'],
			activities: ['Activities', 'Games, apps and other Rich Presence.'],
			activity_details: [
				'Activity details',
				'Details and state lines, party size and artwork. When off, only the activity name is shown.'
			],
			activity_timestamps: ['Elapsed time', 'When an activity started or ends.'],
			spotify: ['Spotify', 'Song, artist, album and album art.'],
			banner: ['Banner', 'Your profile banner.'],
			avatar_decoration: ['Avatar decoration', 'Avatar frame. Imported cosmetics also require Nameplate.'],
			nameplate: ['Nameplate', 'Nameplate. Imported cosmetics also require Avatar decoration.'],
			primary_guild: ['Server tag', 'The server tag next to your name.'],
			badges: ['Badges', 'Includes shared Nitro and boost details.'],
			bio: ['Bio', 'About me and custom preview text.'],
			pronouns: ['Pronouns', 'Your pronouns.'],
			links: ['Links', 'Profile links, preview links and imported connected accounts.'],
			kv: ['Key-value data', 'Values you store with your API key.']
		} as Record<string, [string, string]>,
		hiddenApps: 'Hidden applications',
		hiddenAppsHelp:
			'Activities from these Discord application IDs are never shown. IDs are numbers, for example 367827983903490050.',
		hiddenAppsPlaceholder: 'Application ID',
		hiddenAppsInvalid: 'Application IDs contain digits only.',
		hiddenNames: 'Hidden activities',
		hiddenNamesHelp: 'Activities with these exact names are never shown, for example a game you’d rather keep private.',
		hiddenNamesPlaceholder: 'Activity name',
		listEmpty: 'Nothing hidden yet.',
		listMax: 'You can hide up to {max} entries.',
		listDuplicate: 'That entry is already in the list.',
		needsActivities: 'Turn on Activities to use this.',
		save: 'Save visibility'
	},
	profile: {
		lead: 'Add details Discord doesn’t share with bots.',
		notice: 'Not provided by Discord — shown as your own information.',
		displayName: 'Display name',
		displayNameHelp: 'Replaces your Discord display name on Statuscord. Leave empty to use “{name}”.',
		bio: 'Bio',
		bioHelp: 'Supports Discord Markdown and line breaks.',
		pronouns: 'Pronouns',
		pronounsPlaceholder: 'they/them',
		colors: 'Colours',
		colorsHelp: 'Used by themes that support profile colours.',
		accentColor: 'Accent colour',
		themePrimary: 'Profile theme, primary',
		themeAccent: 'Profile theme, accent',
		useColor: 'Use a custom colour',
		colorValue: '{label} value',
		links: 'Links',
		linksHelp: 'Up to {max} links. Only https:// addresses are allowed.',
		linkLabel: 'Label',
		linkUrl: 'Address',
		linkLabelPlaceholder: 'Website',
		linkUrlPlaceholder: 'https://example.com',
		addLink: 'Add link',
		removeLink: 'Remove link {n}',
		linkN: 'Link {n}',
		badges: 'Declared badges',
		badgesWarning:
			'These badges are not verified by Discord.',
		badgesNone: 'No declarable badges are available on this instance.',
		badgesCount: '{count} of {max} selected',
		accountAge: 'Show an account-age badge',
		accountAgeHelp: 'Calculated from your Discord ID. This isn’t a badge issued by Discord.',
		save: 'Save profile',
		errors: {
			displayName: 'Use 32 characters or fewer.',
			bio: 'Use 400 characters or fewer.',
			pronouns: 'Use 40 characters or fewer.',
			linkLabel: 'Give the link a label of 1–32 characters.',
			linkUrl: 'Use a full https:// address without spaces or quotes.',
			fix: 'Fix the highlighted fields before saving.'
		}
	},
	slug: {
		lead: 'Pick a short address for your public profile.',
		label: 'Custom profile URL',
		help: '2–32 characters: lowercase letters, digits, dot, underscore or hyphen, starting and ending with a letter or digit.',
		save: 'Save URL',
		clear: 'Remove custom URL',
		cleared: 'Custom URL removed.',
		invalid: 'Use 2–32 characters: a–z, 0–9, “.”, “_” or “-”, starting and ending with a letter or digit.',
		reserved: 'That address is reserved. Pick another one.',
		numeric: 'An address can’t be only digits.',
		yourLinks: 'Your links',
		profile: 'Profile page',
		profileById: 'Permanent link (by user ID)',
		unpublishedHint: 'These pages show your profile only while publishing is on.'
	},
	integrations: {
		lead: 'Copy a snippet to show your presence somewhere else. Everything updates live.',
		unpublished: 'Publishing is off, so these links answer “not found” until you switch it on.',
		snippets: {
			markdown: ['Markdown card', 'For a GitHub README or any Markdown page.'],
			html: ['HTML image', 'A card image that links to your profile.'],
			iframe: ['Embed (iframe)', 'A live card that updates without reloading the page.'],
			badge: ['Compact badge', 'A small status badge for READMEs.'],
			png: ['PNG card', 'For places that don’t accept SVG images.'],
			curl: ['REST API', 'Your presence as JSON, in the Lanyard format.'],
			websocket: ['WebSocket (JavaScript)', 'Live updates using the Lanyard protocol.']
		} as Record<string, [string, string]>,
		lanyardTitle: 'Using Lanyard already?',
		lanyardBody:
			'Point your Lanyard client at {host} instead of api.lanyard.rest. REST /v1/users/:id and the WebSocket speak the same protocol, so nothing else changes.',
		otherLinks: 'Other endpoints',
		snapshot: 'Full snapshot (Statuscord format)',
		componentEmbed: 'Link preview embed',
		altCard: 'Discord presence',
		altBadge: 'Discord status',
		iframeTitle: 'Discord presence'
	},
	apiKey: {
		lead: 'Your API key lets your own scripts store key-value data on your profile.',
		active: 'Active key starts with {prefix}…',
		none: 'You don’t have an API key.',
		create: 'Create API key',
		regenerate: 'Create a new key',
		regenerateWarning: 'Creating a new key revokes your current key immediately.',
		revoke: 'Revoke key',
		revoked: 'API key revoked.',
		created: 'New API key created.',
		showOnce: 'Copy this key now. It won’t be shown again.',
		keyLabel: 'Your new API key',
		kvTitle: 'Storing key-value data',
		kvBody:
			'Send a PUT request with the key in the Authorization header. Values are UTF-8 text up to 64 KB and appear in the “kv” object of your presence.',
		kvVisibility: 'Key-value data is public only while “Key-value data” is visible.',
		keyPlaceholder: 'YOUR_API_KEY'
	},
	data: {
		lead: 'Download or delete what Statuscord stores about you.',
		export: 'Download my data',
		exportHelp: 'A JSON file with your settings, profile, card and key-value data.',
		logout: 'Log out',
		logoutHelp: 'Ends this session on this device.',
		deleteTitle: 'Delete everything',
		deleteBody:
			'Deletes your settings, profile, card, API keys, key-value data and sessions, and stops publishing. This can’t be undone.',
		deleteStart: 'Delete my data…',
		deleteConfirmLabel: 'Type {word} to confirm',
		deleteWord: 'delete',
		deleteConfirm: 'Delete permanently',
		deleting: 'Deleting…'
	},
	studio: {
		heading: 'Card Studio',
		lead: 'Design the card shown on your profile page, in embeds and in images.',
		theme: 'Theme',
		layout: 'Card layout',
		profileLayout: 'Profile · banner above the avatar',
		compactLayout: 'Compact · avatar next to the name',
		themeNone: 'No themes are available on this instance yet.',
		tokens: 'Theme settings',
		tokensHelp: 'Override the theme’s defaults. Reset a value to use the theme default.',
		tokensNone: 'This theme has no adjustable settings.',
		tokenReset: 'Reset {label}',
		tokenDefault: 'Default: {value}',
		tokenInvalidColor: 'Use a hex colour like #1e2b31.',
		tokenInvalidLength: 'Use a number from {min} to {max} px.',
		widgets: 'Sections',
		widgetsHelp:
			'Choose which sections appear and their order. Drag the handle, or focus it and use the arrow keys.',
		widgetsNone: 'This instance doesn’t list any sections.',
		widgetShow: 'Show {name}',
		widgetHandle: 'Reorder {name}. Press space to pick up, arrow keys to move, space to drop.',
		widgetPicked: '{name} picked up. Position {pos} of {total}.',
		widgetMoved: '{name} moved to position {pos} of {total}.',
		widgetDropped: '{name} dropped at position {pos} of {total}.',
		widgetCancelled: 'Reorder cancelled. {name} is back at position {pos}.',
		widgetUnknown: 'Unknown section',
		options: 'Options',
		transparent: 'Transparent background',
		transparentHelp: 'Lets the card blend into the page it’s embedded in.',
		transparentUnsupported: 'This theme doesn’t support a transparent background.',
		adaptiveSpotify: 'Match Spotify album colours',
		adaptiveSpotifyHelp: 'While you listen, the card takes its colours from the album art.',
		preview: 'Preview',
		previewTabs: 'Preview format',
		previewHtml: 'Live card',
		previewSvg: 'Image (SVG)',
		previewLoading: 'Updating preview…',
		previewUnavailable:
			'The live preview isn’t available on this server yet. Your changes still save and appear on your card.',
		previewError: 'The preview couldn’t be rendered: {message}',
		previewFrameTitle: 'Card preview',
		previewNote: 'Preview uses your saved visibility and profile settings.',
		save: 'Save card',
		saved: 'Card saved.',
		reset: 'Discard changes',
		importExport: 'Import and export',
		importExportHelp: 'Share a card design as a JSON file. Imported designs are checked again when you save.',
		export: 'Export JSON',
		import: 'Import JSON',
		imported: 'Design imported. Review it, then save.',
		importUnknownTheme: 'Imported. The theme “{theme}” isn’t available here, so pick another one before saving.',
		importErrors: {
			json: 'That file isn’t valid JSON.',
			shape: 'That file isn’t a Statuscord card design.',
			unknownKey: 'Unexpected field “{key}”.',
			field: '“{key}” has the wrong type or is too long.'
		},
		tokensDropped: 'Settings that don’t exist in this theme were removed.'
	},
	notFound: {
		title: 'This page doesn’t exist',
		body: 'Check the address, or go back to your dashboard.',
		back: 'Go to the dashboard'
	}
};

export type Messages = typeof en;

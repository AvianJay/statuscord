// The API supplies English labels. Translate only built-in metadata by stable ID, never
// arbitrary profile values, imported badge names, activity titles, or unrecognized extensions.
import { language } from './locale.svelte.js';

type Labels = Record<string, [zhTW: string, ja: string]>;

function lookup(labels: Labels) {
	return (key: string, fallback: string): string => {
		const lang = language.current;
		if (lang === 'en' || !Object.hasOwn(labels, key)) return fallback;
		return labels[key][lang === 'ja' ? 1 : 0];
	};
}

export const themeName = lookup({
	'album-adaptive': ['專輯配色', 'アルバム連動'],
	'discord-dark': ['Discord 深色', 'Discord ダーク'],
	'discord-light': ['Discord 淺色', 'Discord ライト'],
	minimal: ['極簡', 'ミニマル'],
	pixel: ['像素風', 'ピクセル'],
	terminal: ['終端機', 'ターミナル'],
	transparent: ['透明', '透明']
});

export const themeDescription = lookup({
	'album-adaptive': ['Discord 版面搭配模糊的 Spotify 專輯封面或活動圖片。', 'Spotify のジャケットやアクティビティの画像をぼかして背景にした Discord 風のレイアウト。'],
	'discord-2020': ['經典的 2020 年版：深色頁首、置中頭像、藍紫色活動卡片和大寫標題。', '2020 年の定番デザイン。暗いヘッダーの中央にアバター、青紫のアクティビティカード、大文字の見出し。'],
	'discord-dark': ['Discord 電腦版的深色個人卡片。若已設定個人主題，會套用你的配色。', 'Discord デスクトップ版のダークテーマ。設定済みのプロフィールカラーを反映します。'],
	'discord-light': ['Discord 淺色主題的個人卡片。', 'Discord のライトテーマのプロフィールカード。'],
	minimal: ['清爽淺色版面，無橫幅，搭配細框和系統字型。', 'バナーを省き、細い枠線とシステムフォントを使った明るいデザイン。'],
	pixel: ['8 位元風格，搭配階梯狀邊框、硬陰影、像素圖片和復古配色。', '階段状の枠、くっきりした影、ドット絵とレトロな配色の 8 ビット風カード。'],
	terminal: ['磷光綠終端機，搭配掃描線和等寬字型。', '走査線と等幅フォントを使った蛍光グリーンのターミナル。'],
	transparent: ['背景透明，白字搭配柔和陰影，適合直播畫面和深色頁面。', '背景を透明にして白い文字に柔らかな影を付けます。配信画面や暗いページ向け。'],
	'windows-xp': ['Luna 藍色視窗，搭配標題列、群組方塊和綠色分段進度列。', 'Luna ブルーのウィンドウにタイトルバー、グループ枠、緑のブロック型プログレスバー。']
});

export const widgetName = lookup({
	header: ['頁首', 'ヘッダー'],
	badges: ['徽章', 'バッジ'],
	custom_status: ['自訂狀態', 'カスタムステータス'],
	bio: ['自我介紹', '自己紹介'],
	activities: ['活動', 'アクティビティ'],
	platforms: ['裝置', 'デバイス'],
	links: ['連結', 'リンク'],
	member_since: ['加入日期', '登録日']
});

export const widgetDescription = lookup({
	header: ['橫幅、頭像與上線狀態、顯示名稱、使用者名稱、人稱代名詞和伺服器標籤', 'バナー、状態付きアバター、表示名、ユーザー名、代名詞、サーバータグ'],
	badges: ['個人資料徽章', 'プロフィールのバッジ'],
	custom_status: ['自訂狀態和表情符號', 'カスタムステータスと絵文字'],
	bio: ['Statuscord 自我介紹（支援部分 Discord Markdown 語法）', 'Statuscord の自己紹介（Discord Markdown の一部に対応）'],
	activities: ['遊戲及其他 Rich Presence 動態', 'ゲームなどのリッチプレゼンス'],
	spotify: ['正在聆聽的歌曲、封面和播放進度', '再生中の曲、ジャケット、再生位置'],
	platforms: ['電腦、手機和網頁版圖示，以各裝置的狀態著色', 'PC、スマホ、ブラウザのアイコンを各デバイスの状態に合わせて色分け'],
	links: ['個人資料中的連結', 'プロフィールのリンク'],
	member_since: ['Discord 帳號建立日期', 'Discord のアカウント作成日']
});

export const tokenLabel = lookup({
	background: ['卡片背景', 'カード背景'],
	surface: ['區塊背景', 'セクション背景'],
	text: ['文字', 'テキスト'],
	text_strong: ['標題與名稱', '見出しと名前'],
	text_muted: ['次要文字', '補足テキスト'],
	link: ['連結', 'リンク'],
	accent: ['強調色', 'アクセント'],
	banner: ['橫幅底色（無圖片時）', 'バナーの色（画像なしの場合）'],
	border: ['邊框', '枠線'],
	pill: ['標籤背景', 'ラベル背景'],
	code: ['程式碼背景', 'コード背景'],
	track: ['進度列底色', 'プログレスバーの背景'],
	progress: ['進度列', 'プログレスバー'],
	status_online: ['線上', 'オンライン'],
	status_idle: ['閒置', '退席中'],
	status_dnd: ['請勿打擾', '取り込み中'],
	status_offline: ['離線', 'オフライン'],
	status_streaming: ['直播中', '配信中'],
	width: ['卡片寬度', 'カードの幅'],
	radius: ['卡片圓角半徑', 'カードの角丸半径'],
	section_radius: ['區塊圓角半徑', 'セクションの角丸半径'],
	border_width: ['邊框寬度', '枠線の太さ'],
	banner_height: ['橫幅高度', 'バナーの高さ'],
	avatar_size: ['頭像大小', 'アバターのサイズ'],
	font_size: ['基本字級', '基本フォントサイズ'],
	font: ['字型', 'フォント'],
	font_heading: ['標題字型', '見出しフォント'],
	font_mono: ['等寬字型', '等幅フォント'],
	avatar_shape: ['頭像形狀', 'アバターの形'],
	shadow: ['陰影', '影'],
	backdrop: ['背景圖片', '背景画像']
});

export const tokenChoice = lookup({
	circle: ['圓形', '円形'], square: ['方形', '正方形'], rounded: ['圓角', '角丸'],
	roundedFont: ['圓體', '丸ゴシック'],
	none: ['無', 'なし'], soft: ['柔和', '柔らかい'], hard: ['清晰', 'くっきり'],
	album: ['專輯封面', 'アルバムジャケット'], system: ['系統', 'システム'],
	serif: ['襯線體', 'セリフ体'], mono: ['等寬', '等幅'], terminal: ['終端機', 'ターミナル'],
	pixel: ['像素', 'ピクセル'], discord: ['Discord', 'Discord'], tahoma: ['Tahoma', 'Tahoma']
});

export const familyLabel = lookup({
	other: ['其他', 'その他'], guild_booster: ['伺服器加成', 'サーバーブースト'],
	premium_tenure: ['Nitro 年資', 'Nitro 継続期間'], gifting: ['贈禮', 'ギフト'],
	account_age: ['帳號年資', 'アカウント利用年数'], streaming: ['直播', '配信'],
	game_time: ['遊戲時間', 'プレイ時間'], game_variety: ['遊戲種類', 'ゲームの種類']
});

// Picker options only. Never rewrite names returned from a user import or shown inside the actual Discord payload.
export const badgeOption = lookup({
	'legacy_username': ['原名為⋯', '以前のユーザー名…'],
	'quest_completed': ['完成一項任務', 'クエストをクリア'],
	'orb_profile_badge': ['Discord 寶珠', 'Discord オーブ'],
	'guild_booster_lvl1': ['伺服器加成（1 個月）', 'サーバーブースト（1 か月）'],
	'guild_booster_lvl2': ['伺服器加成（2 個月）', 'サーバーブースト（2 か月）'],
	'guild_booster_lvl3': ['伺服器加成（3 個月）', 'サーバーブースト（3 か月）'],
	'guild_booster_lvl4': ['伺服器加成（6 個月）', 'サーバーブースト（6 か月）'],
	'guild_booster_lvl5': ['伺服器加成（9 個月）', 'サーバーブースト（9 か月）'],
	'guild_booster_lvl6': ['伺服器加成（12 個月）', 'サーバーブースト（12 か月）'],
	'guild_booster_lvl7': ['伺服器加成（15 個月）', 'サーバーブースト（15 か月）'],
	'guild_booster_lvl8': ['伺服器加成（18 個月）', 'サーバーブースト（18 か月）'],
	'guild_booster_lvl9': ['伺服器加成（24 個月）', 'サーバーブースト（24 か月）'],
	'premium_tenure_1_month_v2': ['Nitro 青銅（1 個月）', 'Nitro ブロンズ（1 か月）'],
	'premium_tenure_3_month_v2': ['Nitro 白銀（3 個月）', 'Nitro シルバー（3 か月）'],
	'premium_tenure_6_month_v2': ['Nitro 黃金（6 個月）', 'Nitro ゴールド（6 か月）'],
	'premium_tenure_12_month_v2': ['Nitro 白金（12 個月）', 'Nitro プラチナ（12 か月）'],
	'premium_tenure_24_month_v2': ['Nitro 鑽石（24 個月）', 'Nitro ダイヤモンド（24 か月）'],
	'premium_tenure_36_month_v2': ['Nitro 祖母綠（36 個月）', 'Nitro エメラルド（36 か月）'],
	'premium_tenure_60_month_v2': ['Nitro 紅寶石（60 個月）', 'Nitro ルビー（60 か月）'],
	'premium_tenure_72_month_v2': ['Nitro 蛋白石（72 個月）', 'Nitro オパール（72 か月）'],
	'gifting:1495878284498440192': ['送出 1 份禮物', '1 件のギフトを贈る'],
	'gifting:1495878348587536515': ['送出 2 份禮物', '2 件のギフトを贈る'],
	'gifting:1495878394632474785': ['送出 3 份禮物', '3 件のギフトを贈る'],
	'gifting:1495878436579840091': ['送出 6 份禮物', '6 件のギフトを贈る'],
	'gifting:1506325197932990504': ['送出 10 份禮物', '10 件のギフトを贈る'],
	'gifting:1506325268141314208': ['送出 20 份禮物', '20 件のギフトを贈る'],
	'account_age:one_year': ['帳號年資 1 年', 'アカウント利用 1 年'],
	'account_age:two_years': ['帳號年資 2 年', 'アカウント利用 2 年'],
	'account_age:three_years': ['帳號年資 3 年', 'アカウント利用 3 年'],
	'account_age:four_years': ['帳號年資 4 年', 'アカウント利用 4 年'],
	'account_age:five_years': ['帳號年資 5 年', 'アカウント利用 5 年'],
	'account_age:six_years': ['帳號年資 6 年', 'アカウント利用 6 年'],
	'account_age:seven_years': ['帳號年資 7 年', 'アカウント利用 7 年'],
	'account_age:eight_years': ['帳號年資 8 年', 'アカウント利用 8 年'],
	'account_age:nine_years': ['帳號年資 9 年', 'アカウント利用 9 年'],
	'account_age:ten_years': ['帳號年資 10 年', 'アカウント利用 10 年'],
	'streaming:newcomer': ['直播新手', '新人'],
	'streaming:fledgling': ['初露頭角', '駆け出し'],
	'streaming:breakout': ['嶄露鋒芒', 'ブレイク'],
	'streaming:standout': ['拔尖好手', '注目の配信者'],
	'streaming:trendsetter': ['潮流先驅', 'トレンドセッター'],
	'streaming:headliner': ['主打主播', 'ヘッドライナー'],
	'streaming:star': ['直播明星', 'スター'],
	'streaming:sensation': ['轟動全場', '話題の人'],
	'streaming:visionary': ['遠見先驅', 'ビジョナリー'],
	'streaming:phenomenon': ['傳奇主播', '伝説の配信者'],
	'game_time:casual': ['休閒玩家', '気軽なプレイヤー'],
	'game_time:recreational': ['娛樂玩家', '趣味のプレイヤー'],
	'game_time:dedicated': ['專注玩家', '熱心なプレイヤー'],
	'game_time:committed': ['投入玩家', '打ち込むプレイヤー'],
	'game_time:serious': ['認真玩家', '本気のプレイヤー'],
	'game_time:devoted': ['熱血玩家', '夢中のプレイヤー'],
	'game_time:seasoned': ['資深玩家', 'ベテラン'],
	'game_time:ironclad': ['鋼鐵意志', '鉄壁の意志'],
	'game_time:unshakeable': ['堅定不移', '揺るがぬ意志'],
	'game_time:eternal': ['永恆玩家', '永遠のプレイヤー'],
	'game_variety:sampler': ['初次體驗', 'お試しプレイヤー'],
	'game_variety:dabbler': ['淺嚐多款', '好奇心旺盛なプレイヤー'],
	'game_variety:enthusiast': ['遊戲愛好者', 'ゲーム愛好家'],
	'game_variety:ranger': ['遊俠', 'レンジャー'],
	'game_variety:explorer': ['探索者', '探検家'],
	'game_variety:adventurer': ['冒險家', '冒険家'],
	'game_variety:voyager': ['航行者', '旅人'],
	'game_variety:maverick': ['獨行俠', '一匹狼'],
	'game_variety:polymath': ['博學玩家', '博識なプレイヤー'],
	'game_variety:universalist': ['全能玩家', '万能プレイヤー']
});

export const apiError = lookup({
	consent_required: ['請先確認公開須知。', '公開に関する注意事項を確認してください。'],
	invalid_import: ['匯入欄位無效，請檢查匯出資料後再試。', 'インポート項目が無効です。データを確認して再試行してください。'],
	empty_import: ['請至少選取一個欄位。', '項目を 1 つ以上選択してください。'],
	wrong_account: ['匯出資料與目前登入的 Discord 帳號不符。', '現在ログイン中の Discord アカウントとデータが一致しません。'],
	invalid_format: ['檔案格式或版本不受支援。', 'ファイル形式またはバージョンが未対応です。'],
	too_large: ['檔案大小超過限制。', 'ファイルサイズが上限を超えています。'],
	invalid_badge: ['含有不支援的徽章。', '未対応のバッジが含まれています。'],
	invalid_slug: ['個人網址無效。', 'プロフィール URL が無効です。'],
	slug_taken: ['這個網址已有人使用，請選擇其他網址。', 'この URL はすでに使われています。別の URL をお選びください。']
});

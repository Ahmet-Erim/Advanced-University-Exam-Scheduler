// Öğretim Üyesi paneli - React paneli
function InstructorDashboard() {
	const [currentUser, setCurrentUser] = React.useState(null);
	const [loading, setLoading] = React.useState(true);
	const [courses, setCourses] = React.useState([]);
	const [exams, setExams] = React.useState([]);
	const [showExamModal, setShowExamModal] = React.useState(false);
	const [examDetail, setExamDetail] = React.useState(null);
	const [examDetailLoading, setExamDetailLoading] = React.useState(false);
	const [showExtraInvigilatorModal, setShowExtraInvigilatorModal] = React.useState(false);
	const [extraInvigilatorDetail, setExtraInvigilatorDetail] = React.useState(null);
	const [extraInvigilatorLoading, setExtraInvigilatorLoading] = React.useState(false);
	const [extraInvigilatorRequesting, setExtraInvigilatorRequesting] = React.useState({}); // { [classroom_id]: true }
	const [extraInvigilatorConfirm, setExtraInvigilatorConfirm] = React.useState(null);
	const [expandedCourseGroups, setExpandedCourseGroups] = React.useState(() => new Set());

	// === İlk giriş tanıtımı (Öğretim Üyesi) ===
	const [showIntroPrompt, setShowIntroPrompt] = React.useState(false);
	const [introPromptMode, setIntroPromptMode] = React.useState("first"); // 'first' | 'manual'
	const [showIntro, setShowIntro] = React.useState(false);
	const [introPages, setIntroPages] = React.useState([]);
	const [introIndex, setIntroIndex] = React.useState(0);
	const [introLoading, setIntroLoading] = React.useState(false);
	const [introError, setIntroError] = React.useState(null);
	const introAudioRef = React.useRef(null);
	const [introAudioEnded, setIntroAudioEnded] = React.useState(false);
	const [introSubtitleText, setIntroSubtitleText] = React.useState("");
	const [introTime, setIntroTime] = React.useState(0);

	const defaultIntroPages = React.useMemo(
		() => [
			{ title: "Programa Hoş Geldiniz", text: "Bu kısa tanıtımda Öğretim Üyesi panelinin temel bölümlerini göreceksiniz.", image: null, audio: null },
			{ title: "Derslerim", text: "Derslerinizi ve sınav detaylarını görüntüleyebilirsiniz.", image: null, audio: null },
			{ title: "Gözetmenlik Programım", text: "Gözetmenlik programınızı görüntüleyebilir; Excel veya PDF olarak indirebilirsiniz.", image: null, audio: null },
		],
		[]
	);

	// Toast bildirimleri (dashboard.css içindeki .toast-* stilleri ile uyumlu)
	const ensureToastContainer = () => {
		let container = document.getElementById("toast-container");
		if (container) return container;
		container = document.createElement("div");
		container.id = "toast-container";
		container.className = "toast-container";
		document.body.appendChild(container);
		return container;
	};

	const triggerToast = (variant, title, messageText) => {
		const container = ensureToastContainer();
		const toast = document.createElement("div");
		toast.className = `toast-modern toast-${variant || "success"}`;
		const titleEl = document.createElement("div");
		titleEl.className = "toast-title";
		titleEl.textContent = title || "Bilgi";
		const msgEl = document.createElement("div");
		msgEl.className = "toast-message";
		msgEl.textContent = messageText || "";
		toast.appendChild(titleEl);
		toast.appendChild(msgEl);
		container.appendChild(toast);
		setTimeout(() => {
			toast.classList.add("toast-hide");
			setTimeout(() => toast.remove(), 260);
		}, 2400);
	};

	const loadIntroManifest = async () => {
		setIntroLoading(true);
		setIntroError(null);
		try {
			const res = await fetch("/static/onboarding/instructor/manifest.json", { cache: "no-store" });
			if (!res.ok) {
				setIntroPages(defaultIntroPages);
				return;
			}
			const data = await res.json();
			const pages = Array.isArray(data?.pages) ? data.pages : null;
			setIntroPages(pages && pages.length ? pages : defaultIntroPages);
		} catch (e) {
			setIntroError("Tanıtım içeriği yüklenemedi.");
			setIntroPages(defaultIntroPages);
		} finally {
			setIntroLoading(false);
		}
	};

	const checkInstructorIntroStatus = async () => {
		try {
			const res = await fetch("/api/onboarding/instructor-intro", { credentials: "include" });
			if (!res.ok) return;
			const data = await res.json();
			if (data?.show_prompt) {
				setIntroPromptMode("first");
				setShowIntroPrompt(true);
			}
		} catch (e) {}
	};

	const updateInstructorIntroStatus = async (action) => {
		try {
			await fetch("/api/onboarding/instructor-intro", {
				method: "POST",
				credentials: "include",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ action }),
			});
		} catch (e) {}
	};

	const startIntro = async () => {
		setShowIntroPrompt(false);
		setShowIntro(true);
		setIntroIndex(0);
		setIntroAudioEnded(false);
		await loadIntroManifest();
	};

	const declineIntro = async () => {
		setShowIntroPrompt(false);
		if (introPromptMode === "first") {
			await updateInstructorIntroStatus("decline");
		}
	};

	const openIntroPromptManual = () => {
		setIntroPromptMode("manual");
		setShowIntroPrompt(true);
	};

	const finishIntro = async () => {
		try {
			const audioEl = introAudioRef.current;
			if (audioEl) {
				audioEl.pause();
				audioEl.currentTime = 0;
				audioEl.removeAttribute("src");
				audioEl.load();
			}
		} catch (e) {}
		setShowIntro(false);
		await updateInstructorIntroStatus("complete");
	};

	React.useEffect(() => {
		if (!showIntro) return;
		setIntroAudioEnded(false);

		const pages = introPages && introPages.length ? introPages : defaultIntroPages;
		const page = pages[Math.min(introIndex, pages.length - 1)] || {};
		const audioUrl = page.audio;
		const audioEl = introAudioRef.current;
		if (!audioEl) return;

		if (!audioUrl) {
			try {
				audioEl.pause();
				audioEl.currentTime = 0;
				audioEl.removeAttribute("src");
				audioEl.load();
			} catch (e) {}
			return;
		}

		const resolvedUrl = (() => {
			try {
				return new URL(audioUrl, window.location.href).href;
			} catch (e) {
				return audioUrl;
			}
		})();

		try {
			if (audioEl.src !== resolvedUrl) {
				audioEl.src = audioUrl;
				audioEl.load();
			} else {
				audioEl.currentTime = 0;
			}
		} catch (e) {}

		let cancelled = false;
		const tryPlay = async () => {
			if (cancelled) return;
			try {
				await audioEl.play();
			} catch (e) {}
		};

		const onCanPlay = () => {
			tryPlay();
		};
		audioEl.addEventListener("canplay", onCanPlay);
		tryPlay();

		return () => {
			cancelled = true;
			audioEl.removeEventListener("canplay", onCanPlay);
		};
	}, [showIntro, introIndex, introPages, defaultIntroPages]);

	React.useEffect(() => {
		if (!showIntro) {
			setIntroTime(0);
			return;
		}
		const audioEl = introAudioRef.current;
		if (!audioEl) return;
		const onTime = () => {
			try {
				setIntroTime(Number(audioEl.currentTime) || 0);
			} catch (e) {
				setIntroTime(0);
			}
		};
		onTime();
		audioEl.addEventListener("timeupdate", onTime);
		audioEl.addEventListener("seeked", onTime);
		audioEl.addEventListener("loadedmetadata", onTime);
		return () => {
			audioEl.removeEventListener("timeupdate", onTime);
			audioEl.removeEventListener("seeked", onTime);
			audioEl.removeEventListener("loadedmetadata", onTime);
		};
	}, [showIntro, introIndex]);

	React.useEffect(() => {
		if (!showIntro) {
			setIntroSubtitleText("");
			return;
		}

		const pages = introPages && introPages.length ? introPages : defaultIntroPages;
		const page = pages[Math.min(introIndex, pages.length - 1)] || {};
		const audioEl = introAudioRef.current;

		const raw = page.subtitles;
		const staticText = typeof page.subtitle === "string" ? page.subtitle : "";
		const hasSubtitlesArray = Array.isArray(raw) && raw.length > 0;

		const normalizeObjectCues = (items) => {
			const cues = [];
			for (const item of items) {
				if (!item || typeof item !== "object") continue;
				const start = Number(item.start ?? item.from ?? item.at);
				if (!Number.isFinite(start)) continue;
				const end = item.end ?? item.to;
				const endNum = end == null ? null : Number(end);
				const text = typeof item.text === "string" ? item.text : "";
				cues.push({ start, end: Number.isFinite(endNum) ? endNum : null, text });
			}
			cues.sort((a, b) => a.start - b.start);
			for (let i = 0; i < cues.length; i++) {
				if (cues[i].end == null && i < cues.length - 1) cues[i].end = cues[i + 1].start;
			}
			return cues;
		};

		const normalizeStringCues = (items) => {
			// string array -> 0, 5, 10 ... varsayımı
			const cues = [];
			for (let i = 0; i < items.length; i++) {
				const text = typeof items[i] === "string" ? items[i] : "";
				cues.push({ start: i * 5, end: (i + 1) * 5, text });
			}
			return cues;
		};

		const cues = hasSubtitlesArray
			? typeof raw[0] === "string"
				? normalizeStringCues(raw)
				: normalizeObjectCues(raw)
			: [];

		if (!audioEl || !page.audio || cues.length === 0) {
			setIntroSubtitleText(staticText || "");
			return;
		}

		let rafId = null;
		let active = true;
		const update = () => {
			if (!active) return;
			const t = Number(audioEl.currentTime) || 0;
			let chosen = "";
			for (const c of cues) {
				if (!c) continue;
				const inRange = t >= c.start && (c.end == null || t < c.end);
				if (inRange) chosen = c.text;
			}
			setIntroSubtitleText(chosen || staticText || "");
			rafId = window.requestAnimationFrame(update);
		};
		rafId = window.requestAnimationFrame(update);

		return () => {
			active = false;
			try {
				if (rafId != null) window.cancelAnimationFrame(rafId);
			} catch (e) {}
		};
	}, [showIntro, introIndex, introPages, defaultIntroPages]);

	const getInitials = (fullName) => {
		const parts = String(fullName || "")
			.trim()
			.split(/\s+/)
			.filter(Boolean);
		if (parts.length === 0) return "";
		const first = parts[0][0] || "";
		const last = (parts.length > 1 ? parts[parts.length - 1][0] : "") || "";
		return (first + last).toUpperCase();
	};

	// Ders adından baştaki kısaltma/kod kısmını kaldır (örn: "YZM326 ..." -> "...")
	const getCourseFullName = (courseName) => {
		const s = String(courseName || "").trim();
		if (!s) return "";
		const parts = s.split(/\s+/).filter(Boolean);
		if (parts.length <= 1) return s;
		const first = parts[0];
		const looksLikeCode = /^(?=.*[A-Za-zÇĞİÖŞÜçğıöşü])(?=.*\d)[A-Za-zÇĞİÖŞÜçğıöşü0-9-]+$/.test(first);
		return looksLikeCode ? parts.slice(1).join(" ").trim() : s;
	};

	// Aynı "tam ders adı"na sahip dersleri grupla (kodlar yok sayılır)
	const courseGroups = React.useMemo(() => {
		const map = new Map();
		(courses || []).forEach((c) => {
			const fullName = getCourseFullName(c?.name);
			const key = (fullName || String(c?.name || "")).trim().toUpperCase();
			if (!map.has(key)) {
				map.set(key, { key, displayName: fullName || String(c?.name || ""), items: [] });
			}
			map.get(key).items.push(c);
		});
		// İstenen: kümelenmiş dersler (aynı isimli birden fazla ders) tabloda en üstte görünsün
		return Array.from(map.values()).sort((a, b) => {
			const aGrouped = (a?.items?.length || 0) > 1;
			const bGrouped = (b?.items?.length || 0) > 1;
			if (aGrouped !== bGrouped) return aGrouped ? -1 : 1;
			return String(a?.displayName || "").localeCompare(String(b?.displayName || ""), "tr", { sensitivity: "base" });
		});
	}, [courses]);

	React.useEffect(() => {
		fetch("/api/auth/me", { credentials: "include" })
			.then((res) => {
				if (!res.ok) throw new Error("Not authenticated");
				return res.json();
			})
			.then((data) => {
				if (data.role !== "Öğretim Üyesi") {
					alert("Bu sayfaya erisim yetkiniz yok!");
					window.location.href = "/";
					return;
				}
				setCurrentUser(data);
				loadData();
				checkInstructorIntroStatus();
			})
			.catch(() => {
				window.location.href = "/";
			});
	}, []);

	const renderIntroPromptModal = () => {
		if (!showIntroPrompt) return null;
		return React.createElement(
			"div",
			{ className: "onboarding-overlay", role: "dialog", "aria-modal": true },
			React.createElement("div", { className: "onboarding-backdrop", onClick: declineIntro }),
			React.createElement(
				"div",
				{ className: "onboarding-modal card-modern" },
				React.createElement("h4", { className: "mb-2" }, "Program Tanıtımı"),
				React.createElement(
					"p",
					{ className: "text-muted mb-3" },
					introPromptMode === "first"
						? "İlk girişiniz olduğu için kısa bir tanıtım göstermek ister misiniz?"
						: "Tanıtımı izlemek ister misiniz?"
				),
				React.createElement(
					"div",
					{ className: "d-flex gap-2 justify-content-end" },
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: declineIntro },
						"Hayır"
					),
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-primary", onClick: startIntro },
						"Evet"
					)
				)
			)
		);
	};

	const renderIntroOverlay = () => {
		if (!showIntro) return null;
		const pages = introPages && introPages.length ? introPages : defaultIntroPages;
		const page = pages[Math.min(introIndex, pages.length - 1)] || {};
		const resolveTimedImage = (p, tSeconds) => {
			const fallback = p && p.image ? p.image : null;
			const raw = p && Array.isArray(p.images) ? p.images : null;
			if (!raw || raw.length === 0) return fallback;
			const entries = raw
				.map((it) => {
					if (!it || typeof it !== "object") return null;
					const start = Number(it.start ?? it.at ?? 0);
					const src = it.src || it.image;
					if (!src || !Number.isFinite(start)) return null;
					return { start, src: String(src) };
				})
				.filter(Boolean)
				.sort((a, b) => a.start - b.start);
			if (!entries.length) return fallback;
			const t = Number(tSeconds);
			let chosen = entries[0].src;
			for (const e of entries) {
				if (Number.isFinite(t) && t >= e.start) chosen = e.src;
			}
			return chosen || fallback;
		};
		const pageImage = resolveTimedImage(page, introTime);
		const avatarSrc = page.avatar || "/static/onboarding/admin/avatar.png";
		const subtitleToShow =
			(typeof introSubtitleText === "string" && introSubtitleText.trim() ? introSubtitleText : "") ||
			(page && typeof page.subtitle === "string" ? page.subtitle : "");
		const isFirst = introIndex <= 0;
		const isLast = introIndex >= pages.length - 1;
		const formatStepNumber = (index) => String(index + 1).padStart(2, "0");
		const goToIndex = (targetIndex) => {
			setIntroAudioEnded(false);
			setIntroIndex(() => {
				const safeIndex = Math.max(0, Math.min(pages.length - 1, targetIndex));
				return safeIndex;
			});
		};

		const goPrev = () => {
			setIntroAudioEnded(false);
			setIntroIndex((i) => Math.max(0, i - 1));
		};
		const goNext = () => {
			setIntroAudioEnded(false);
			setIntroIndex((i) => Math.min(pages.length - 1, i + 1));
		};

		return React.createElement(
			"div",
			{ className: "onboarding-overlay", role: "dialog", "aria-modal": true },
			React.createElement("div", { className: "onboarding-backdrop" }),
			React.createElement(
				"div",
				{ className: "onboarding-modal onboarding-modal-wide card-modern" },
				React.createElement(
					"div",
					{ className: "d-flex justify-content-between align-items-start gap-2 mb-2" },
					React.createElement(
						"div",
						null,
						React.createElement("h4", { className: "mb-1" }, page.title || "Tanıtım"),
						React.createElement(
							"div",
							{ className: "text-muted" },
							`${introIndex + 1} / ${pages.length}`
						)
					),
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: finishIntro },
						"Atla"
					)
				),
				introLoading && React.createElement("div", { className: "alert alert-modern alert-info" }, "Yükleniyor..."),
				introError && React.createElement("div", { className: "alert alert-modern alert-warning" }, introError),
				React.createElement(
					"div",
					{ className: "onboarding-body" },
					React.createElement(
						"div",
						{ className: "onboarding-layout" },
						React.createElement(
							"div",
							{ className: "onboarding-nav" },
							React.createElement(
								"div",
								{ className: "onboarding-nav-heading text-muted" },
								"Sayfalar"
							),
							React.createElement(
								"div",
								{ className: "onboarding-nav-list" },
								pages.map((p, idx) =>
									React.createElement(
										"button",
										{
											type: "button",
											key: `intro-nav-${idx}`,
											className: `onboarding-nav-item${idx === introIndex ? " active" : ""}`,
											onClick: () => goToIndex(idx),
										},
										React.createElement(
											"div",
											{ className: "onboarding-nav-item-inner" },
											React.createElement(
												"div",
												{ className: "onboarding-nav-num" },
												`${formatStepNumber(idx)}-`
											),
											React.createElement(
												"div",
												{ className: "onboarding-nav-title" },
												(p && p.title) || "Tanıtım"
											)
										)
									)
								)
							)
						),
						React.createElement(
							"div",
							{ className: "onboarding-content" },
							page.text && React.createElement("p", { className: "mb-3" }, page.text),
							pageImage &&
								React.createElement(
									"div",
									{ className: "onboarding-image-wrap" },
									React.createElement("img", {
										className: "onboarding-image",
										src: pageImage,
										alt: page.title || "Tanıtım görseli",
										loading: "lazy",
									}),
									React.createElement("img", {
										className: "onboarding-avatar",
										src: avatarSrc,
										alt: "Avatar",
										draggable: false,
										onError: (e) => {
											try {
												e.currentTarget.style.display = "none";
											} catch (_) {}
										},
									}),
									subtitleToShow &&
										React.createElement("div", { className: "onboarding-subtitle" }, subtitleToShow)
								)
						)
					),
					React.createElement("audio", {
						ref: introAudioRef,
						className: "onboarding-audio",
						src: page.audio ? page.audio : undefined,
						preload: "auto",
						playsInline: true,
						"aria-hidden": true,
						onPlay: () => setIntroAudioEnded(false),
						onEnded: () => {
						setIntroAudioEnded(true);
						try {
							if (page && page.audio) {
								triggerToast(
									"success",
									"Tanıtım",
									isLast ? "Tanıtım tamamlandı. Çıkış yapmak için bitir butonuna basabilirsiniz." : "Bir sonraki sayfaya geçmek için İleri'ye basabilirsiniz."
								);
							}
						} catch (_) {}
					},
					})
				),
				React.createElement(
					"div",
					{ className: "d-flex justify-content-between align-items-center mt-3 gap-2" },
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: goPrev, disabled: isFirst },
						"Geri"
					),
					React.createElement(
						"div",
						{ className: "d-flex gap-2" },
						!isLast
							? React.createElement(
								"button",
								{
									className: `btn btn-modern btn-primary onboarding-next-btn${introAudioEnded && page.audio ? " onboarding-next-btn-flash" : ""}`,
									onClick: goNext,
								},
								"İleri"
							)
							: React.createElement(
								"button",
								{
									className: `btn btn-modern btn-success onboarding-finish-btn${introAudioEnded && page.audio ? " onboarding-finish-btn-flash" : ""}`,
									onClick: finishIntro,
								},
								"Bitir"
							)
					)
				)
			)
		);
	};

	const loadData = async () => {
		try {
			const res = await fetch("/api/instructor/info", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setCourses(data.courses || []);
				setExams(data.exams || []);
			}
		} catch (e) {
			// yoksay
		} finally {
			setLoading(false);
		}
	};

	const handleLogout = async () => {
		await fetch("/api/auth/logout", { method: "POST", credentials: "include" });
		window.location.href = "/";
	};

	// Yardımcı: öğretim üyesi sınav programını CSV olarak indir
	const exportInstructorScheduleToCSV = () => {
		const table = document.getElementById("instructor-schedule-table");
		if (!table) return;
		// UTF-8 BOM ekleyerek Excel'in Türkçe karakterleri doğru algılamasını sağla
		let csv = "\uFEFF";
		for (const row of table.rows) {
			const cells = Array.from(row.cells).map((cell) => '"' + (cell.innerText || "").replace(/"/g, '""') + '"');
			csv += cells.join(";") + "\r\n";
		}
		const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = "sinav_programim_hoca.csv";
		link.click();
	};

	// Yardımcı: öğretim üyesi sınav programını XLSX olarak indir (ekrandaki tabloya göre)
	const exportInstructorScheduleToXLSX = () => {
		if (!window.XLSX || !XLSX.utils || !XLSX.writeFile) {
			alert("Excel kütüphanesi yüklenemedi. Lütfen sayfayı yenileyip tekrar deneyin.");
			return;
		}
		const table = document.getElementById("instructor-schedule-table");
		if (!table) {
			alert("Sınav programı tablosu bulunamadı.");
			return;
		}
		try {
			const wb = XLSX.utils.table_to_book(table, { sheet: "Sınav Programı" });
			const wsName = wb.SheetNames?.[0];
			const ws = wsName ? wb.Sheets[wsName] : null;
			if (ws) {
				ws["!cols"] = [{ wch: 14 }, { wch: 12 }, { wch: 40 }, { wch: 14 }, { wch: 18 }];
			}
			XLSX.writeFile(wb, "sinav_programim_hoca.xlsx");
		} catch (e) {
			console.error("XLSX export hatası", e);
			alert("Excel'e aktarılırken bir hata oluştu.");
		}
	};

	// Öğretim üyesi sınav programını PDF olarak indir (WeasyPrint)
	const downloadInstructorSchedulePDF = async () => {
		if (!exams || exams.length === 0) {
			alert("Henüz sınav programı oluşturulmamış.");
			return;
		}
		try {
			const res = await fetch("/api/instructor/schedule/pdf", { method: "GET", credentials: "include" });
			if (!res.ok) {
				let msg = `PDF indirilemedi (HTTP ${res.status}).`;
				try {
					const data = await res.json();
					if (data && data.message) msg = data.message;
				} catch (_) {
					// ignore
				}
				alert(msg);
				return;
			}
			const blob = await res.blob();
			const url = window.URL.createObjectURL(blob);
			const a = document.createElement("a");
			a.href = url;
			a.download = "sinav_programi.pdf";
			document.body.appendChild(a);
			a.click();
			a.remove();
			setTimeout(() => window.URL.revokeObjectURL(url), 1000);
		} catch (e) {
			console.error("PDF indirme hatası", e);
			alert("PDF indirirken bir hata oluştu. Lütfen tekrar deneyin.");
		}
	};

	// Sınav detayını açan modal tetikleyici
	const openExamDetail = async (examId) => {
		setShowExamModal(true);
		setExamDetail(null);
		setExamDetailLoading(true);
		try {
			const res = await fetch(`/api/exams/${examId}/detail`, { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setExamDetail(data);
			} else {
				setExamDetail({ error: "Detay yüklenemedi." });
			}
		} catch (e) {
			setExamDetail({ error: "Detay yüklenemedi." });
		} finally {
			setExamDetailLoading(false);
		}
	};

	// Ek gözetmen talebi modalı
	const openExtraInvigilatorModal = async (examId) => {
		setShowExtraInvigilatorModal(true);
		setExtraInvigilatorDetail(null);
		setExtraInvigilatorLoading(true);
		setExtraInvigilatorConfirm(null);
		try {
			const res = await fetch(`/api/exams/${examId}/detail`, { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setExtraInvigilatorDetail(data);
			} else {
				const data = await res.json().catch(() => ({}));
				setExtraInvigilatorDetail({ error: data?.message || "Detay yüklenemedi." });
			}
		} catch (e) {
			setExtraInvigilatorDetail({ error: "Detay yüklenemedi." });
		} finally {
			setExtraInvigilatorLoading(false);
		}
	};

	const confirmAdditionalInvigilatorRequest = (examId, courseName, classroomId, classroomName) => {
		setExtraInvigilatorConfirm({
			examId,
			courseName: String(courseName || "").trim(),
			classroomId,
			classroomName: String(classroomName || "").trim(),
		});
	};

	const requestAdditionalInvigilator = async (examId, classroomId) => {
		setExtraInvigilatorRequesting((prev) => ({ ...prev, [classroomId]: true }));
		try {
			const res = await fetch(`/api/instructor/exams/${examId}/additional-invigilator-requests`, {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify({ classroom_id: classroomId }),
			});
			const data = await res.json().catch(() => ({}));
			if (!res.ok) {
				alert(data?.message || "Talep gönderilemedi.");
				return;
			}
			alert(data?.message || "Ek gözetmen talebi gönderildi.");
		} catch (e) {
			alert("Talep gönderilemedi.");
		} finally {
			setExtraInvigilatorRequesting((prev) => {
				const next = { ...prev };
				delete next[classroomId];
				return next;
			});
		}
	};

	const renderExamDetailModal = () => {
		if (!showExamModal) return null;
		const data = examDetail;
		const exam = data && data.exam ? data.exam : null;
		const classrooms = data && data.classrooms ? data.classrooms : [];
		return React.createElement("div", { className: "modal-overlay", onClick: () => setShowExamModal(false) },
			React.createElement("div", { className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement("div", { className: "modal-header-modern" },
					React.createElement("h4", null, "Sınav Detayı"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowExamModal(false) }, "×")
				),
				React.createElement("div", { className: "modal-body-modern" },
					examDetailLoading && React.createElement("div", null, "Yükleniyor..."),
					!examDetailLoading && !exam && !data?.error && React.createElement("div", null, "Veri bulunamadı."),
					!examDetailLoading && data?.error && React.createElement("div", { className: "alert alert-modern alert-danger" }, data.error),
					!examDetailLoading && exam && React.createElement(React.Fragment, null,
						React.createElement("div", { className: "mb-3" },
							React.createElement("p", null, React.createElement("strong", null, "Tarih: "), exam.exam_date),
							React.createElement("p", null, React.createElement("strong", null, "Saat: "), `${exam.start_time} - ${exam.end_time}`),
							React.createElement("p", null, React.createElement("strong", null, "Ders: "), exam.course_name),
							React.createElement("p", null, React.createElement("strong", null, "Sınav Süresi: "), (exam.exam_duration || "") + " dk"),
							React.createElement("p", null, React.createElement("strong", null, "Bölüm: "), exam.department_name),
							React.createElement("p", null, React.createElement("strong", null, "Fakülte: "), exam.faculty_name)
						),
						classrooms.map((c) =>
							React.createElement("div", { key: c.classroom_id, className: "mb-3" },
								React.createElement("h5", { className: "mb-1" }, c.classroom_name),
								React.createElement("p", null,
									React.createElement("strong", null, "Gözetmen(ler): "),
									c.invigilators && c.invigilators.length > 0 ? c.invigilators.join(", ") : "-"
								),
								React.createElement("div", null,
									React.createElement("strong", null, "Öğrenciler:"),
									c.students && c.students.length > 0
										? React.createElement("ul", { className: "mt-1" }, c.students.map((s) => React.createElement("li", { key: s.student_id }, s.full_name)))
										: React.createElement("p", { className: "mt-1" }, "Öğrenci atanmadı.")
								)
							)
						)
					)
				),
				React.createElement("div", { className: "modal-footer-modern" },
					React.createElement("button", { className: "btn btn-modern btn-secondary", onClick: () => setShowExamModal(false) }, "Kapat")
				)
			)
		);
	};

	const renderExtraInvigilatorModal = () => {
		if (!showExtraInvigilatorModal) return null;
		const data = extraInvigilatorDetail;
		const exam = data && data.exam ? data.exam : null;
		const classrooms = data && data.classrooms ? data.classrooms : [];
		const confirm = extraInvigilatorConfirm;
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowExtraInvigilatorModal(false) },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Ek Gözetmen Talebi"),
					React.createElement(
						"button",
						{ className: "btn-close-modern", onClick: () => setShowExtraInvigilatorModal(false) },
						"×"
					)
				),
				React.createElement(
					"div",
					{ className: "modal-body-modern" },
					extraInvigilatorLoading && React.createElement("div", null, "Yükleniyor..."),
					!extraInvigilatorLoading && !exam && !data?.error && React.createElement("div", null, "Veri bulunamadı."),
					!extraInvigilatorLoading && data?.error && React.createElement("div", { className: "alert alert-modern alert-danger" }, data.error),
					!extraInvigilatorLoading && confirm && React.createElement(
						"div",
						{ className: "alert alert-modern alert-warning", style: { marginBottom: 16 } },
						React.createElement(
							"div",
							null,
							`${confirm.courseName || "[COURSE NAME]"} sınavı için ${confirm.classroomName || "[CLASSROOM NAME]"} dersliğine ek gözetmen talep etmek istediğinize emin misiniz?`
						),
						React.createElement(
							"div",
							{ className: "d-flex flex-wrap gap-2 mt-2" },
							React.createElement(
								"button",
								{
									className: "btn btn-modern btn-outline-primary btn-sm",
									disabled: !!extraInvigilatorRequesting[confirm.classroomId],
									onClick: async () => {
										await requestAdditionalInvigilator(confirm.examId, confirm.classroomId);
										setExtraInvigilatorConfirm(null);
									},
								},
								"Evet"
							),
							React.createElement(
								"button",
								{
									className: "btn btn-modern btn-outline-secondary btn-sm",
									onClick: () => setExtraInvigilatorConfirm(null),
								},
								"Hayır"
							)
						)
					),
					!extraInvigilatorLoading && exam &&
						React.createElement(
							React.Fragment,
							null,
							React.createElement(
								"div",
								{ className: "mb-3" },
								React.createElement("p", null, React.createElement("strong", null, "Tarih: "), exam.exam_date),
								React.createElement("p", null, React.createElement("strong", null, "Saat: "), `${exam.start_time} - ${exam.end_time}`),
								React.createElement("p", null, React.createElement("strong", null, "Ders: "), exam.course_name)
							),
							classrooms.map((c) =>
								React.createElement(
									"div",
									{ key: c.classroom_id, className: "mb-3" },
									React.createElement("h5", { className: "mb-1" }, c.classroom_name),
									React.createElement(
										"p",
										null,
										React.createElement("strong", null, "Gözetmen(ler): "),
										c.invigilators && c.invigilators.length > 0 ? c.invigilators.join(", ") : "-"
									),
									React.createElement(
										"div",
										{ className: "d-flex flex-wrap gap-2" },
										React.createElement(
											"button",
											{
												className: "btn btn-modern btn-outline-primary btn-sm",
												disabled: !!extraInvigilatorRequesting[c.classroom_id],
												onClick: () =>
												confirmAdditionalInvigilatorRequest(exam.id, exam.course_name, c.classroom_id, c.classroom_name),
											},
											extraInvigilatorRequesting[c.classroom_id] ? "Gönderiliyor..." : "Gözetmen talep et"
										)
									)
								)
							)
						)
				),
				React.createElement(
					"div",
					{ className: "modal-footer-modern" },
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: () => setShowExtraInvigilatorModal(false) },
						"Kapat"
					)
				)
			)
		);
	};

	if (loading) {
		return React.createElement("div", { className: "loading-modern" }, React.createElement("div", { className: "spinner" }));
	}

	return React.createElement(
		"div",
		{ className: "admin-dashboard" },
		React.createElement(
			"header",
			{ className: "dashboard-header" },
			React.createElement("h2", null, "Öğretim Üyesi Paneli"),
			React.createElement(
				"div",
				{ className: "user-info-header" },
				React.createElement(
					"div",
					{ className: "user-chip" },
					React.createElement("span", { className: "user-avatar" }, getInitials(currentUser?.full_name)),
					React.createElement("span", null, `Hoş geldiniz, ${currentUser.full_name}`)
				),
				React.createElement(
					"button",
					{
						type: "button",
						className: "help-btn",
						onClick: openIntroPromptManual,
						title: "Program tanıtımı",
						"aria-label": "Program tanıtımı",
					},
					"?"
				),
				React.createElement(
					"button",
					{ onClick: handleLogout, className: "btn btn-modern btn-secondary ms-3" },
					"Çıkış"
				)
			)
		),
		React.createElement(
			"div",
			{ className: "dashboard-content" },
			// Derslerim kartı
			React.createElement(
				"div",
				{ className: "card-modern mb-4" },
				React.createElement("h4", null, "Derslerim"),
				React.createElement(
					"table",
					{ className: "table table-modern" },
					React.createElement(
						"thead",
						null,
						React.createElement(
							"tr",
							null,
							React.createElement("th", null, "Ders Adi"),
							React.createElement("th", null, "Bölüm"),
							React.createElement("th", null, "Ogrenci Sayisi"),
							React.createElement("th", null, "Sinav Var mi?"),
							React.createElement("th", null, "Detay")
						)
					),
					React.createElement(
						"tbody",
						null,
						courses.length === 0 &&
							React.createElement(
								"tr",
								null,
								React.createElement(
									"td",
									{ colSpan: 5, className: "text-center" },
									"Henuz ders atanmamis."
								)
							),
						courses.length > 0 &&
							courseGroups.flatMap((g) => {
								if (!g || !g.items || g.items.length === 0) return [];
								if (g.items.length === 1) {
									const c = g.items[0];
									return [
										React.createElement(
											"tr",
											{ key: c.id },
											React.createElement("td", null, c.name),
											React.createElement("td", null, c.department_name || "-"),
											React.createElement("td", null, c.student_count),
											React.createElement("td", null, c.exam_exists ? "Evet" : "Hayir"),
											React.createElement(
												"td",
												null,
												c.exam_id
													? React.createElement(
														"div",
														{ className: "d-flex flex-wrap gap-2" },
														React.createElement(
															"button",
															{
																className: "btn btn-modern btn-outline-primary btn-sm",
																onClick: () => openExamDetail(c.exam_id),
															},
															"Detay"
														),
														React.createElement(
															"button",
															{
																className: "btn btn-modern btn-outline-secondary btn-sm",
																onClick: () => openExtraInvigilatorModal(c.exam_id),
															},
															"Ek gözetmen talebi"
														)
													)
													: "-"
											)
										)
									];
								}

								const isExpanded = expandedCourseGroups.has(g.key);
								const groupRow = React.createElement(
									"tr",
									{
										key: `group-${g.key}`,
										onClick: () =>
											setExpandedCourseGroups((prev) => {
												const next = new Set(prev);
												if (next.has(g.key)) next.delete(g.key);
												else next.add(g.key);
												return next;
											}),
										style: { cursor: "pointer" },
									},
									React.createElement(
										"td",
										null,
										React.createElement("span", { style: { marginRight: "8px" } }, "▼"),
										g.displayName
									),
									React.createElement(
										"td",
										{ colSpan: 4, className: "text-center" },
										"Ders bilgilerini görüntülemek için tıklayınız."
									)
								);

								const childRows = !isExpanded
									? []
									: g.items.map((c) =>
										React.createElement(
											"tr",
											{ key: `child-${c.id}` },
											React.createElement("td", { style: { paddingLeft: "24px" } }, c.name),
											React.createElement("td", null, c.department_name || "-"),
											React.createElement("td", null, c.student_count),
											React.createElement("td", null, c.exam_exists ? "Evet" : "Hayir"),
											React.createElement(
												"td",
												null,
												c.exam_id
													? React.createElement(
														"div",
														{ className: "d-flex flex-wrap gap-2" },
														React.createElement(
															"button",
															{
																className: "btn btn-modern btn-outline-primary btn-sm",
																onClick: (ev) => {
																	ev.stopPropagation();
																	openExamDetail(c.exam_id);
																},
															},
															"Detay"
														),
														React.createElement(
															"button",
															{
																className: "btn btn-modern btn-outline-secondary btn-sm",
																onClick: (ev) => {
																	ev.stopPropagation();
																	openExtraInvigilatorModal(c.exam_id);
																},
															},
															"Ek gözetmen talebi"
														)
													)
													: "-"
											)
										)
									);

								return [groupRow, ...childRows];
							})
					)
				)
			),
			// Gözetmenlik Programım kartı
			React.createElement(
				"div",
				{ className: "card-modern" },
				React.createElement("h4", null, "Gözetmenlik Programım"),
				React.createElement(
					"div",
					{ className: "d-flex flex-wrap gap-2 mb-3" },
					React.createElement(
						"button",
						{
							className: "btn btn-modern btn-outline-primary",
							onClick: exportInstructorScheduleToXLSX,
						},
						"Excel'e Aktar"
					),
					React.createElement(
						"button",
						{
							className: "btn btn-modern btn-outline-secondary",
							onClick: downloadInstructorSchedulePDF,
						},
						"PDF İndir"
					)
				),
				React.createElement(
					"table",
					{ className: "table table-modern", id: "instructor-schedule-table" },
					React.createElement(
						"thead",
						null,
						React.createElement(
							"tr",
							null,
							React.createElement("th", null, "Tarih"),
							React.createElement("th", null, "Saat"),
							React.createElement("th", null, "Ders"),
							React.createElement("th", null, "Sinav Suresi"),
							React.createElement("th", null, "Derslik")
						)
					),
					React.createElement(
						"tbody",
						null,
						exams.length === 0 &&
							React.createElement(
								"tr",
								null,
								React.createElement(
									"td",
									{ colSpan: 5, className: "text-center" },
									"Henuz sinav programi olusturulmamis."
								)
							),
						exams.map((e) =>
							React.createElement(
								"tr",
								{ key: e.id },
								React.createElement("td", null, e.exam_date),
								React.createElement("td", null, `${e.start_time} - ${e.end_time}`),
								React.createElement("td", null, e.course_name),
								React.createElement("td", null, (e.exam_duration || "") + " dk"),
								React.createElement("td", null, e.classroom_names || "-")
							)
						)
					)
				)
			)
		),
		renderExamDetailModal(),
		renderExtraInvigilatorModal(),
		renderIntroPromptModal(),
		renderIntroOverlay()
	);
}

const instructorRoot = document.getElementById("root");
if (instructorRoot) {
	const instructorApp = ReactDOM.createRoot(instructorRoot);
	instructorApp.render(React.createElement(InstructorDashboard));
}

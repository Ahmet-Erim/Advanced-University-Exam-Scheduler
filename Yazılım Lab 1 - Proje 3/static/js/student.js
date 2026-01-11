// Öğrenci paneli - React paneli
function StudentDashboard() {
	const [currentUser, setCurrentUser] = React.useState(null);
	const [loading, setLoading] = React.useState(true);
	const [courses, setCourses] = React.useState([]);
	const [exams, setExams] = React.useState([]);

	// === İlk giriş tanıtımı (Öğrenci) ===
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
			{ title: "Programa Hoş Geldiniz", text: "Bu kısa tanıtımda Öğrenci panelinin temel bölümlerini göreceksiniz.", image: null, audio: null },
			{ title: "Kayıtlı Olduğum Dersler", text: "Bu bölümde kayıtlı olduğunuz dersleri görüntüleyebilirsiniz.", image: null, audio: null },
			{ title: "Sınav Programım", text: "Sınav programınızı görüntüleyebilir; Excel veya PDF olarak indirebilirsiniz.", image: null, audio: null },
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
			const res = await fetch("/static/onboarding/student/manifest.json", { cache: "no-store" });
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

	const checkStudentIntroStatus = async () => {
		try {
			const res = await fetch("/api/onboarding/student-intro", { credentials: "include" });
			if (!res.ok) return;
			const data = await res.json();
			if (data?.show_prompt) {
				setIntroPromptMode("first");
				setShowIntroPrompt(true);
			}
		} catch (e) {}
	};

	const updateStudentIntroStatus = async (action) => {
		try {
			await fetch("/api/onboarding/student-intro", {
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
			await updateStudentIntroStatus("decline");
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
		await updateStudentIntroStatus("complete");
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

	React.useEffect(() => {
		fetch("/api/auth/me", { credentials: "include" })
			.then((res) => {
				if (!res.ok) throw new Error("Not authenticated");
				return res.json();
			})
			.then((data) => {
				if (data.role !== "Öğrenci") {
					alert("Bu sayfaya erisim yetkiniz yok!");
					window.location.href = "/";
					return;
				}
				setCurrentUser(data);
				loadData();
				checkStudentIntroStatus();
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
			const res = await fetch("/api/student/info", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setCourses(data.courses || []);
				setExams(data.exams || []);
			}
		} catch (e) {}
		setLoading(false);
	};

	const handleLogout = async () => {
		await fetch("/api/auth/logout", { method: "POST", credentials: "include" });
		window.location.href = "/";
	};

	// Yardımcı: öğrenci sınav programını CSV olarak indir
	const exportStudentScheduleToCSV = () => {
		const table = document.getElementById("student-schedule-table");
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
		link.download = "sinav_programim_ogrenci.csv";
		link.click();
	};

	// Yardımcı: öğrenci sınav programını XLSX olarak indir (geniş sütunlar)
	const exportStudentScheduleToXLSX = () => {
		const table = document.getElementById("student-schedule-table");
		if (!table) return;
		if (!window.XLSX || !XLSX.utils || !XLSX.writeFile) {
			alert("Excel kütüphanesi yüklenemedi. Lütfen sayfayı yenileyip tekrar deneyin.");
			return;
		}
		const wb = XLSX.utils.book_new();
		const ws = XLSX.utils.table_to_sheet(table, { raw: true });
		// Sütun genişlikleri (Tarih, Saat, Ders, Sınav Süresi, Derslik)
		ws["!cols"] = [
			{ wch: 12 },
			{ wch: 18 },
			{ wch: 30 },
			{ wch: 15 },
			{ wch: 25 },
		];
		XLSX.utils.book_append_sheet(wb, ws, "Sınav Programım");
		XLSX.writeFile(wb, "sinav_programim_ogrenci.xlsx");
	};

	// Yardımcı: Türkçe karakter destekli PDF belgesi
	const createDocWithTurkishFont = async (JsPDFCtor) => {
		const doc = new JsPDFCtor("p", "pt", "a4");
		try {
			if (!window.__pdfTurkishFontLoaded) {
				const res = await fetch("/static/fonts/Poppins-Regular.ttf");
				if (res.ok) {
					const buf = await res.arrayBuffer();
					const bytes = new Uint8Array(buf);
					let binary = "";
					for (let i = 0; i < bytes.length; i++) {
						binary += String.fromCharCode(bytes[i]);
					}
					const base64 = btoa(binary);
					doc.addFileToVFS("Poppins-Regular.ttf", base64);
					doc.addFont("Poppins-Regular.ttf", "Poppins", "normal");
					window.__pdfTurkishFontLoaded = true;
				} else {
					console.warn("Poppins-Regular.ttf bulunamadı, varsayılan font kullanılacak.");
				}
			}
			doc.setFont("Poppins", "normal");
		} catch (e) {
			console.error("PDF font yükleme hatası", e);
		}
		return doc;
	};

	// Öğrenci sınav programını PDF olarak indir (Türkçe karakter destekli)
	const downloadStudentSchedulePDF = async () => {
		try {
			const res = await fetch("/api/student/schedule/pdf", { credentials: "include" });
			if (!res.ok) {
				const data = await res.json().catch(() => null);
				alert((data && data.message) || "PDF indirilemedi.");
				return;
			}

			const blob = await res.blob();
			const url = URL.createObjectURL(blob);
			const a = document.createElement("a");
			a.href = url;
			a.download = "sinav_programim_ogrenci.pdf";
			document.body.appendChild(a);
			a.click();
			a.remove();
			URL.revokeObjectURL(url);
		} catch (e) {
			console.error("Student schedule PDF download failed", e);
			alert("PDF indirilemedi.");
		}
	};

	if (loading) {
		return React.createElement("div", { className: "loading-modern" }, React.createElement("div", { className: "spinner" }));
	}

	return React.createElement(
		"div",
		{ className: "admin-dashboard" },
		React.createElement(
			"div",
			{ className: "dashboard-header" },
			React.createElement("h2", null, "Öğrenci Paneli"),
			React.createElement(
				"div",
				{ className: "user-info-header" },
				React.createElement(
					"div",
					{ className: "user-chip" },
					React.createElement("span", { className: "user-avatar" }, getInitials(currentUser?.full_name)),
					React.createElement("span", null, "Hoş geldiniz, " + currentUser.full_name)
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
			React.createElement(
				"div",
				{ className: "card-modern mb-4" },
				React.createElement("h4", null, "Kayıtlı Oldugum Dersler"),
				React.createElement(
					"table",
					{ className: "table table-modern" },
					React.createElement(
						"thead",
						null,
						React.createElement(
							"tr",
							null,
							React.createElement("th", null, "Ders Adı"),
							React.createElement("th", null, "Öğretim Üyesi"),
							React.createElement("th", null, "Sınav Var mı?")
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
									{ colSpan: 3, className: "text-center" },
									"Henuz ders kaydınız yok."
								)
							),
						courses.map((c) =>
							React.createElement(
								"tr",
								{ key: c.id },
								React.createElement("td", null, c.name),
								React.createElement("td", null, c.instructor_name),
								React.createElement("td", null, c.exam_exists ? "Evet" : "Hayir")
							)
						)
					)
				)
			),
			React.createElement(
				"div",
				{ className: "card-modern" },
				React.createElement("h4", null, "Sınav Programım"),
				React.createElement(
					"div",
					{ className: "d-flex flex-wrap gap-2 mb-3" },
					React.createElement(
						"button",
						{
							className: "btn btn-modern btn-outline-primary",
							onClick: exportStudentScheduleToXLSX,
						},
						"Excel'e Aktar"
					),
					React.createElement(
						"button",
						{
							className: "btn btn-modern btn-outline-secondary",
							onClick: downloadStudentSchedulePDF,
						},
						"PDF İndir"
					)
				),
				React.createElement(
					"table",
					{ className: "table table-modern", id: "student-schedule-table" },
					React.createElement(
						"thead",
						null,
						React.createElement(
							"tr",
							null,
							React.createElement("th", null, "Tarih"),
							React.createElement("th", null, "Saat"),
							React.createElement("th", null, "Ders"),
							React.createElement("th", null, "Sınav Süresi"),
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
									"Henuz sınav programi olusturulmamis."
								)
							),
						exams.map((e) =>
							React.createElement(
								"tr",
								{ key: e.id },
								React.createElement("td", null, e.exam_date),
								React.createElement("td", null, e.start_time + " - " + e.end_time),
								React.createElement("td", null, e.course_name),
								React.createElement("td", null, (e.exam_duration || "") + " dk"),
								React.createElement("td", null, e.classroom_names || "-")
							)
						)
					)
				)
			)
		),
		renderIntroPromptModal(),
		renderIntroOverlay()
	);
}

const studentRoot = document.getElementById("root");
if (studentRoot) {
	const studentApp = ReactDOM.createRoot(studentRoot);
	studentApp.render(React.createElement(StudentDashboard));
}

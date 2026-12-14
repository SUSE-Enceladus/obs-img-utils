# Copyright (c) 2019 SUSE LLC, All rights reserved.
#
# This file is part of obs-img-utils. obs-img-utils provides
# an api and command line utilities for images in OBS.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import pytest
from unittest.mock import patch, PropertyMock

from obs_img_utils.api import OBSImageUtil, package_type
from obs_img_utils.exceptions import (
    DownloadMetadataFileExceptionOBS
)


class TestAPI:
    def setup_method(self, cls):
        self.downloader = OBSImageUtil(
            'https://provo-mirror.opensuse.org/repositories/',
            'openSUSE-Leap-15.0',
            arch='x86_64',
            target_directory='tests/data',
            profile='Azure'
        )

    def test_version_compare(self):
        result = self.downloader._version_compare('1.0', '2.0', '<=')
        assert result

        result = self.downloader._version_compare('1.0', '1.0', '==')
        assert result

        result = self.downloader._version_compare('1.1', '1.0', '>')
        assert result

        result = self.downloader._version_compare('1.0', '2.0', '<')
        assert result

        result = self.downloader._version_compare(
            '25.0.6_ce',
            '25.0.5_ce',
            '>'
        )
        assert result

        result = self.downloader._version_compare(
            '25.0.6_ce-98.115.1',
            '25.0.6_df-98.112.1',
            '>'
        )
        assert not result

    @patch.object(OBSImageUtil, '_get_image_checksum')
    @patch('obs_img_utils.api.time')
    def test_wait_for_new_image(self, mock_time, mock_get_checksum):
        self.downloader.image_checksum = 'ABC12345678890'
        mock_get_checksum.return_value = '12345678890ABC'
        self.downloader.wait_for_new_image()

    def test_lookup_package(self):
        packages = {'fake'}
        condition = {'package_name': 'test', 'version': '1.0'}

        # Package does not exist
        result = self.downloader._lookup_package(packages, condition)
        assert result is False

        package = package_type(
            name='test',
            version='0.2',
            release='1.1',
            arch='x86_64',
            license='MIT',
            checksum='ABC1234567890'
        )
        packages = {'test': package}

        # Version mismatch
        result = self.downloader._lookup_package(packages, condition)
        assert result is False

        condition = {'package_name': 'test', 'release': '1.2'}

        # release mismatch
        result = self.downloader._lookup_package(packages, condition)
        assert result is False

    @patch(
        'obs_img_utils.api.OBSImageUtil.base_file_name',
        new_callable=PropertyMock
    )
    def test_download_metadata_file(self, mock_base_file_name):
        mock_base_file_name.return_value = 'image-base-name'

        # Test success (defaults)
        with patch.object(
            self.downloader.remote,
            'fetch_to_dir',
            return_value='/tmp/metadata'
        ) as mock_fetch:
            self.downloader.download_metadata_file()
            assert self.downloader.image_metadata_file == '/tmp/metadata'
            mock_fetch.assert_called_with(
                'image-base-name',
                self.downloader.base_regex,
                self.downloader.target_directory,
                ['report']
            )

        # Test success (with prefix and ext arguments)
        prefix = 'test_prefix'
        ext = 'test_ext'
        expected_regex = self.downloader.base_regex.replace(
            '^',
            f'^{prefix}',
            1
        )

        with patch.object(
            self.downloader.remote,
            'fetch_to_dir',
            return_value='/tmp/metadata'
        ) as mock_fetch:
            self.downloader.download_metadata_file(ext=ext, prefix=prefix)
            mock_fetch.assert_called_with(
                f'{prefix}image-base-name',
                expected_regex,
                self.downloader.target_directory,
                [ext]
            )

        # Test failure
        with patch.object(
            self.downloader.remote,
            'fetch_to_dir',
            return_value=None
        ):
            with pytest.raises(DownloadMetadataFileExceptionOBS) as error:
                self.downloader.download_metadata_file()
            assert 'No image metadata found matching' in str(error.value)

    @patch.object(OBSImageUtil, 'download_metadata_file')
    def test_parse_report_file_binaryarch(self, mock_download, tmp_path):
        report_file = tmp_path / 'report'
        report_file.write_text(
            '<report buildtime="test_buildtime">\n'
            '<binary name="NetworkManager-libnm" epoch="1" version="1.30.0" '
            'release="7.el8" binaryarch="x86_64" license="LGPLv2+" '
            'project="SUSE:RES-8:EPAM" repository="sll8-as"/>\n'
            '<binary name="NetworkManager" epoch="1" version="1.30.0" '
            'release="7.el8" binaryarch="x86_64" '
            'license="GPLv2+ and LGPLv2+" project="SUSE:RES-8:EPAM" '
            'repository="sll8-as" arch="x86_64"/>\n'
            '<binary name="acl" version="2.4.0" release="1.el8_10" '
            'binaryarch="x86_64" license="GPLv2+" project="SUSE:RES-8:EPAM"'
            ' repository="sll8-base" arch="x86_64"/>\n'
            '</report>'
        )
        self.downloader.image_metadata_file = str(report_file)
        packages = self.downloader.parse_report_file()
        mock_download.assert_called_once_with('report')
        assert 'NetworkManager-libnm' in packages
        assert packages['NetworkManager-libnm'].arch == 'x86_64'

    def test_target_directory_creation(self, tmp_path):
        target_dir = tmp_path / 'nested' / 'target' / 'dir'
        assert not target_dir.exists()
        OBSImageUtil(
            'https://provo-mirror.opensuse.org/repositories/',
            'openSUSE-Leap-15.0',
            arch='x86_64',
            target_directory=str(target_dir),
            profile='Azure'
        )
        assert target_dir.is_dir()

    def test_import_without_distutils(self):
        import importlib
        import sys
        import obs_img_utils.api

        with patch.dict(
            sys.modules,
            {'distutils': None, 'distutils.dir_util': None}
        ):
            importlib.reload(obs_img_utils.api)
